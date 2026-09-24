"""Step 1: read Google Takeout watch history into a clean table.

Accepts the Takeout .zip as downloaded, or an extracted watch-history.json,
anywhere inside the input folder. Output: work/events.parquet (one row per watch).
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

import pandas as pd

from .common import Paths, detect_timezone, fail, load_config, pct, say

VIDEO_ID_RE = re.compile(r"(?:[?&]v=|/shorts/|youtu\.be/|/live/)([\w-]{11})")
WATCH_PREFIX = re.compile(r"^(Watched|Viewed)\s+")


def _looks_like_watch_history(data) -> bool:
    if not isinstance(data, list) or not data:
        return False
    sample = [r for r in data[:200] if isinstance(r, dict)]
    watched = sum(1 for r in sample if "time" in r and ("titleUrl" in r or str(r.get("title", "")).startswith("Watched")))
    searched = sum(1 for r in sample if str(r.get("title", "")).startswith("Searched for"))
    return watched > searched and watched >= len(sample) * 0.5


def find_history(input_dir: Path) -> list[tuple[str, list]]:
    """Return (source_name, records) for every watch-history JSON found in zips or folders."""
    found, html_only = [], False
    if not input_dir.exists():
        fail(f"Input folder not found: {input_dir}. Put your Takeout .zip (or watch-history.json) there.")
    for p in sorted(input_dir.rglob("*")):
        if p.is_file() and p.suffix.lower() == ".zip":
            with zipfile.ZipFile(p) as z:
                for name in z.namelist():
                    low = name.lower()
                    if low.endswith(".json") and "history" in low:
                        data = json.load(io.TextIOWrapper(z.open(name), encoding="utf-8"))
                        if _looks_like_watch_history(data):
                            found.append((f"{p.name}:{Path(name).name}", data))
                    elif low.endswith("watch-history.html"):
                        html_only = True
        elif p.is_file() and p.suffix.lower() == ".json" and "metadata" not in p.name:
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if _looks_like_watch_history(data):
                found.append((p.name, data))
        elif p.is_file() and p.name.lower().endswith("watch-history.html"):
            html_only = True
    if not found:
        if html_only:
            fail("Found watch history in HTML format only. Re-export from Takeout and choose JSON "
                 "for 'history' (Multiple formats > History > JSON).")
        fail("No watch history JSON found. Expected a Takeout .zip or watch-history.json in the input folder.")
    return found


def classify(rec: dict, title: str, channel: str | None) -> str:
    """One bucket per row, in priority order."""
    if rec.get("header") == "YouTube Music" or "music.youtube.com" in (rec.get("titleUrl") or ""):
        return "music"
    details = rec.get("details") or []
    names = " ".join(d.get("name", "") for d in details) if isinstance(details, list) else str(details)
    if "Google Ads" in names:
        return "ad"
    if not rec.get("titleUrl"):
        return "removed"
    if title.startswith("http"):
        return "unresolved"
    if not channel:
        return "no_channel"
    return "video"


def run(paths: Paths) -> pd.DataFrame:
    cfg = load_config()
    tz = detect_timezone(cfg)
    sources = find_history(paths.input)
    rows = []
    for src, data in sources:
        for rec in data:
            if not isinstance(rec, dict):
                continue
            title = WATCH_PREFIX.sub("", rec.get("title") or "").strip()
            subs = rec.get("subtitles") or []
            channel = subs[0].get("name") if subs else None
            url = rec.get("titleUrl")
            m = VIDEO_ID_RE.search(url or "")
            rows.append({
                "time_utc": rec.get("time"), "title": title, "video_id": m.group(1) if m else None,
                "url": url, "channel": channel, "channel_url": subs[0].get("url") if subs else None,
                "row_class": classify(rec, title, channel), "source": src,
            })
    df = pd.DataFrame(rows)
    df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True, errors="coerce", format="ISO8601")
    df = df.dropna(subset=["time_utc"])
    df["time_local"] = df["time_utc"].dt.tz_convert(tz)
    df["date"] = df["time_local"].dt.strftime("%Y-%m-%d")
    df["hour"] = df["time_local"].dt.hour
    df["dow"] = df["time_local"].dt.dayofweek  # 0 = Monday
    df["year_month"] = df["time_local"].dt.strftime("%Y-%m")
    df["year"] = df["time_local"].dt.year

    before = len(df)
    has_id = df["video_id"].notna()
    df = pd.concat([df[has_id].drop_duplicates(["video_id", "time_utc"]),
                    df[~has_id].drop_duplicates(["title", "time_utc"])]).sort_values("time_utc").reset_index(drop=True)
    df.attrs["timezone"] = tz
    df.to_parquet(paths.events, index=False)

    c = df["row_class"].value_counts()
    n = len(df)
    say(f"Read {len(sources)} history file(s). Timezone: {tz}")
    say(f"  entries: {before:,} loaded, {before - n:,} duplicates removed, {n:,} kept")
    say(f"  videos you can analyse:   {int(c.get('video', 0)):>7,}  ({pct(c.get('video', 0), n)})")
    say(f"  YouTube Music plays:      {int(c.get('music', 0)):>7,}  (left out)")
    say(f"  ads:                      {int(c.get('ad', 0)):>7,}  (left out)")
    say(f"  removed / private videos: {int(c.get('removed', 0)):>7,}  (no title left, left out)")
    say(f"  other unusable rows:      {int(c.get('unresolved', 0) + c.get('no_channel', 0)):>7,}")
    return df
