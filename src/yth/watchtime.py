"""Step 4: attach video details, separate Shorts, drop streams that inflate hours.

The hours themselves are computed later (per topic, with your completion
settings), so this step only labels each watch.
"""
from __future__ import annotations

import pandas as pd

from .common import Paths, say

SHORT_MAX = 60        # seconds: always a Short at or below this
AMBIGUOUS_MAX = 180   # 61-180 s: Short only if the /shorts/ check (or URL / #shorts) says so
PERPETUAL = 6 * 3600  # > 6 h = 24/7 stream or sleep loop, not a watched video


def run(paths: Paths) -> pd.DataFrame:
    ev = pd.read_parquet(paths.events)
    e = ev[ev.row_class == "video"].copy()
    has_meta = paths.videos.exists()
    if has_meta:
        vid = pd.read_parquet(paths.videos)
        e = e.merge(vid, on="video_id", how="left")
        e["found"] = e["found"].fillna(False).astype(bool)
    else:
        for c in ("found", "duration_sec", "category_id", "published_at", "default_lang", "tags"):
            e[c] = None

    norepeat = set()
    if paths.blocklist.exists():  # lines: a channel name, "video:<id>" (drop it), or "norepeat:<id>" (keep, but not in On repeat)
        lines = [l.strip() for l in paths.blocklist.read_text().splitlines() if l.strip() and not l.startswith("#")]
        block = {l for l in lines if not l.startswith(("video:", "norepeat:"))}
        bad_ids = {l[6:] for l in lines if l.startswith("video:")}
        norepeat = {l[9:] for l in lines if l.startswith("norepeat:")}
        n0 = len(e)
        e = e[~e.channel.isin(block) & ~e.video_id.isin(bad_ids)]
        say(f"Blocklist: removed {n0 - len(e):,} entries ({len(block)} channel(s), {len(bad_ids)} video(s))")
    e["norepeat"] = e.video_id.isin(norepeat)

    dur = pd.to_numeric(e["duration_sec"], errors="coerce")
    url_short = e["url"].fillna("").str.contains("/shorts/") | e["title"].fillna("").str.lower().str.contains("#short")
    checked = pd.Series(dtype=object)
    if paths.shorts_cache.exists():
        sc = pd.read_parquet(paths.shorts_cache)
        checked = e["video_id"].map(dict(zip(sc.video_id, sc.is_short)))
    else:
        checked = pd.Series([None] * len(e), index=e.index)
    amb = dur.between(SHORT_MAX + 1, AMBIGUOUS_MAX)
    e["is_short"] = (url_short | (dur <= SHORT_MAX) | (amb & checked.ne(False))).fillna(False).astype(bool)

    # live / perpetual streams: a live-now stream reports length 0; 24/7 streams are huge
    e["is_stream"] = (dur == 0) | (dur > PERPETUAL)
    e["duration_sec"] = dur
    e.to_parquet(paths.enriched, index=False)

    n = len(e)
    say(f"Watches: {n:,} total  |  Shorts {int(e.is_short.sum()):,}  |  long-form {int((~e.is_short).sum()):,}"
        f"  |  live/24-7 streams {int(e.is_stream.sum()):,} (kept out of hours)")
    if not has_meta:
        say("  No video lengths (no-key mode): Shorts can only be spotted from their links, so this split is rough.")
    return e
