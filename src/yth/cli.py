"""yth command line.

    uv run yth all            run every step on your data in private/input/
    uv run yth all --demo     run on the synthetic demo data
    uv run yth <step>         ingest | check | enrich | watchtime | categorize | build
    uv run yth doctor         check your computer is ready (Python, disk, RAM, Ollama)
    uv run yth open           open your dashboard in the browser

Every step prints only numbers and status, never titles or channel names.
"""
from __future__ import annotations

import argparse
import platform
import shutil
import subprocess
import sys
import webbrowser

from . import categorize, completeness, dashboard, enrich, ingest, insights, watchtime
from .common import ROOT, load_config, paths_for, say


def doctor() -> None:
    say(f"Python {platform.python_version()} on {platform.system()} {platform.machine()}")
    free = shutil.disk_usage(ROOT).free / 1e9
    say(f"Free disk: {free:.0f} GB {'(ok)' if free > 5 else '(low: local AI models need 2 to 6 GB)'}")
    try:
        import os
        ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9
    except (ValueError, OSError, AttributeError):
        ram = None
    if ram:
        tier = "qwen3:1.7b" if ram < 10 else ("qwen3:4b" if ram < 20 else "qwen3:8b")
        say(f"RAM: {ram:.0f} GB -> suggested local model: {tier}")
    say(f"Ollama installed: {'yes' if shutil.which('ollama') else 'no'}")
    try:
        import sentence_transformers  # noqa: F401
        say("Local 'sort by meaning' model: installed")
    except ImportError:
        say("Local 'sort by meaning' model: not installed (optional: uv sync --extra local-ai)")
    say(f"Claude Code CLI: {'yes' if shutil.which('claude') else 'no'} | Codex CLI: {'yes' if shutil.which('codex') else 'no'}")
    cfg = load_config()
    say(f"Config: enrich={cfg.get('enrich', {}).get('mode')} llm={cfg.get('categorize', {}).get('llm')} "
        f"embeddings={cfg.get('categorize', {}).get('embeddings')}")


def open_dashboard(paths) -> None:
    f = paths.dashboard
    if not f.exists():
        say("No dashboard yet. Run: uv run yth all")
        return
    say(f"Opening {f.relative_to(ROOT)} in your browser")
    if sys.platform == "darwin":
        subprocess.run(["open", str(f)])
    else:
        webbrowser.open(f.as_uri())


def main() -> None:
    ap = argparse.ArgumentParser(prog="yth", description="An honest, private year-in-review of your YouTube history.")
    ap.add_argument("step", choices=["all", "ingest", "check", "enrich", "watchtime", "categorize", "build", "doctor", "open"])
    ap.add_argument("--demo", action="store_true", help="use the synthetic demo data")
    a = ap.parse_args()
    paths = paths_for(a.demo)
    steps = {
        "ingest": lambda: ingest.run(paths),
        "check": lambda: completeness.run(paths),
        "enrich": lambda: enrich.run(paths, demo=a.demo),
        "watchtime": lambda: watchtime.run(paths),
        "categorize": lambda: categorize.run(paths),
        "build": lambda: dashboard.run(paths, insights.run(paths), demo=a.demo),
    }
    if a.step == "doctor":
        return doctor()
    if a.step == "open":
        return open_dashboard(paths)
    order = list(steps) if a.step == "all" else [a.step]
    for i, name in enumerate(order, 1):
        if len(order) > 1:
            say(f"\n[{i}/{len(order)}] {name}")
        steps[name]()
    if a.step in ("all", "build"):
        say(f"\nDashboard ready: {paths.dashboard.relative_to(ROOT)}  (open it with: uv run yth open{' --demo' if a.demo else ''})")


if __name__ == "__main__":
    main()
