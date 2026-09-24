"""Shared paths, config loading and the privacy-safe reporter.

PRIVACY RULE FOR THIS WHOLE PACKAGE: nothing that identifies a video (title,
channel, video id, URL) is ever printed. Only counts, percentages, dates and
status lines go to the terminal, because an AI assistant may be reading it.
Everything personal lives under private/ and is shown only in the dashboard.
"""
from __future__ import annotations

import os
import sys
import tomllib
from datetime import datetime
from pathlib import Path

ROOT = Path(os.environ.get("YTH_ROOT", Path(__file__).resolve().parents[2]))


class Paths:
    """All file locations for one run. `base` is private/ (real data) or demo/out (synthetic)."""

    def __init__(self, base: Path, input_dir: Path):
        self.base = base
        self.input = input_dir
        self.work = base / "work"
        self.output = base / "output"
        self.events = self.work / "events.parquet"
        self.videos = self.work / "videos.parquet"
        self.enriched = self.work / "events_enriched.parquet"
        self.categories = self.work / "categories.parquet"
        self.llm_cache = self.work / "llm_cache.parquet"
        self.shorts_cache = self.work / "shorts_check.parquet"
        self.dashboard = self.output / "my-youtube-year.html"
        self.overrides = base / "overrides.csv"      # optional: channel,topic
        self.blocklist = base / "blocklist.txt"      # optional: one channel per line
        for d in (self.work, self.output):
            d.mkdir(parents=True, exist_ok=True)


def paths_for(demo: bool) -> Paths:
    if demo:
        return Paths(ROOT / "demo" / "out", ROOT / "demo")
    return Paths(ROOT / "private", ROOT / "private" / "input")


def load_config() -> dict:
    p = ROOT / "config.toml"
    return tomllib.loads(p.read_text()) if p.exists() else {}


def detect_timezone(cfg: dict) -> str:
    tz = cfg.get("general", {}).get("timezone", "auto")
    if tz and tz != "auto":
        return tz
    if os.environ.get("TZ"):
        return os.environ["TZ"]
    try:  # macOS / Linux: /etc/localtime -> .../zoneinfo/Area/City
        target = os.path.realpath("/etc/localtime")
        if "zoneinfo/" in target:
            return target.split("zoneinfo/", 1)[1]
    except OSError:
        pass
    # Windows or unknown: fall back to a fixed UTC offset, e.g. "Etc/GMT-5" for UTC+5
    off = datetime.now().astimezone().utcoffset()
    hours = int(off.total_seconds() // 3600) if off else 0
    return "UTC" if hours == 0 else f"Etc/GMT{-hours:+d}"


def say(msg: str = "") -> None:
    """Print a status line. Callers must only pass numbers and fixed wording."""
    print(msg, flush=True)


def fail(msg: str) -> None:
    print(f"\nSTOPPED: {msg}", file=sys.stderr, flush=True)
    sys.exit(1)


def pct(a: float, b: float) -> str:
    return f"{100 * a / b:.0f}%" if b else "0%"
