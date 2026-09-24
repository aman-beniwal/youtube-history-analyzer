"""Step 3 (optional): look up each video's length, upload date and tags.

Modes (config [enrich] mode):
  api  - YouTube Data API v3 with your key (YOUTUBE_API_KEY in .env). Only video IDs are sent.
         videos.list costs 1 quota unit per 50 videos; the free 10,000 units/day covers ~500k videos.
  none - skip. The dashboard still shows counts, timing and channels, but no hours.
The demo uses demo/video_metadata.json instead of the API.
Results are cached in work/videos.parquet, so re-runs only fetch new videos.
"""
from __future__ import annotations

import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests
from dotenv import load_dotenv

from .common import ROOT, Paths, fail, load_config, say

API = "https://www.googleapis.com/youtube/v3/videos"
ISO_DUR = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")
COLS = ["video_id", "found", "duration_sec", "category_id", "published_at", "default_lang", "tags"]


def iso_to_sec(s):
    m = ISO_DUR.fullmatch(s or "")
    if not m:
        return None
    d, h, mi, se = (int(x) if x else 0 for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def _fetch_batch(ids, key):
    for attempt in range(5):
        r = requests.get(API, params={"part": "contentDetails,snippet", "id": ",".join(ids), "key": key}, timeout=30)
        if r.status_code == 200:
            return r.json()
        if r.status_code in (500, 503):
            time.sleep(2 ** attempt)
            continue
        reason = ""
        try:
            reason = r.json()["error"]["errors"][0]["reason"]
        except Exception:
            pass
        if reason in ("quotaExceeded", "dailyLimitExceeded"):
            fail("YouTube API daily quota used up. Progress is saved; run again tomorrow to continue.")
        fail(f"YouTube API refused the request (HTTP {r.status_code}, {reason or 'no reason given'}). "
             "Check the key in .env and that 'YouTube Data API v3' is enabled for it.")
    fail("YouTube API kept failing (server errors). Try again later; progress is saved.")


def _from_api(todo, cache, paths):
    load_dotenv(ROOT / ".env")
    key = os.getenv("YOUTUBE_API_KEY")
    if not key:
        fail("No YOUTUBE_API_KEY in .env. Add it, or set [enrich] mode = \"none\" in config.toml.")
    rows = []
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        data = _fetch_batch(batch, key)
        got = {}
        for it in data.get("items", []):
            sn, cd = it.get("snippet", {}), it.get("contentDetails", {})
            got[it["id"]] = {"video_id": it["id"], "found": True, "duration_sec": iso_to_sec(cd.get("duration")),
                             "category_id": sn.get("categoryId"), "published_at": sn.get("publishedAt"),
                             "default_lang": sn.get("defaultAudioLanguage") or sn.get("defaultLanguage"),
                             "tags": (" | ".join(sn.get("tags", []))[:500]) or None}
        rows += [got.get(v, dict(zip(COLS, [v, False, None, None, None, None, None]))) for v in batch]
        if (i // 50) % 20 == 0:
            pd.concat([cache, pd.DataFrame(rows)], ignore_index=True).to_parquet(paths.videos, index=False)
            say(f"  looked up {min(i + 50, len(todo)):,} of {len(todo):,}")
        time.sleep(0.05)
    return rows


def _from_demo(todo):
    meta = json.loads((ROOT / "demo" / "video_metadata.json").read_text())
    blank = dict(zip(COLS[1:], [False, None, None, None, None, None]))
    return [{"video_id": v, **{k: meta.get(v, blank).get(k) for k in COLS[1:]}} for v in todo]


def _is_short(vid):
    """youtube.com/shorts/<id> answers 200 for a Short and redirects to /watch for a normal video."""
    try:
        r = requests.head(f"https://www.youtube.com/shorts/{vid}", allow_redirects=False, timeout=10,
                          headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code == 200:
            return True
        if r.status_code in (301, 302, 303, 307, 308) and "/watch" in r.headers.get("location", ""):
            return False
    except requests.RequestException:
        pass
    return None  # unknown (e.g. a cookie-consent redirect)


def shorts_check(paths, videos, mode, demo):
    """Resolve 1-3 minute videos, which may or may not be Shorts."""
    amb = videos[videos.found.astype(bool) & videos.duration_sec.between(61, 180)].video_id.tolist()
    cache = pd.read_parquet(paths.shorts_cache) if paths.shorts_cache.exists() else pd.DataFrame(columns=["video_id", "is_short"])
    todo = [v for v in amb if v not in set(cache.video_id)]
    if demo or mode != "check" or not todo:
        return cache
    say(f"Checking {len(todo):,} videos of 1-3 minutes to see which are Shorts (video IDs only)...")
    res = []
    with ThreadPoolExecutor(16) as ex:
        for i in range(0, len(todo), 500):  # save progress every 500, so a stop loses little
            res += list(ex.map(_is_short, todo[i:i + 500]))
            out = pd.concat([cache, pd.DataFrame({"video_id": todo[:len(res)], "is_short": res})], ignore_index=True)
            out.to_parquet(paths.shorts_cache, index=False)
            say(f"  checked {len(res):,} of {len(todo):,}")
    known = [r for r in res if r is not None]
    say(f"  {sum(known):,} were Shorts, {len(known) - sum(known):,} normal videos, {len(res) - len(known):,} unknown (treated as Shorts)")
    return out


def run(paths: Paths, demo: bool = False) -> None:
    cfg = load_config().get("enrich", {})
    mode = "demo" if demo else cfg.get("mode", "api")
    if mode == "none":
        say("Skipping video lengths (no-key mode). The dashboard will show counts, not hours.")
        return
    ev = pd.read_parquet(paths.events)
    want = sorted(ev.loc[(ev.row_class == "video") & ev.video_id.notna(), "video_id"].unique())
    cache = pd.read_parquet(paths.videos) if paths.videos.exists() else pd.DataFrame(columns=COLS)
    todo = [v for v in want if v not in set(cache.video_id)]
    say(f"Video details: {len(want):,} distinct videos, {len(want) - len(todo):,} already saved, {len(todo):,} to look up")
    rows = _from_demo(todo) if mode == "demo" else (_from_api(todo, cache, paths) if todo else [])
    out = pd.concat([cache, pd.DataFrame(rows, columns=COLS)], ignore_index=True).drop_duplicates("video_id")
    out["found"] = out["found"].fillna(False).astype(bool)
    out.to_parquet(paths.videos, index=False)
    miss = int((~out.found).sum())
    say(f"  found {int(out.found.sum()):,}; deleted or private {miss:,} ({miss / max(len(out), 1):.0%})")
    shorts_check(paths, out, cfg.get("shorts_check", "assume-short"), demo)
