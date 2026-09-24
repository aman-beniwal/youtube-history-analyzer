"""Step 2: is the export complete? Takeout sometimes returns partial history,
and paused history or auto-delete leaves holes. Prints month-level counts only."""
from __future__ import annotations

import pandas as pd

from .common import Paths, say


def run(paths: Paths) -> dict:
    ev = pd.read_parquet(paths.events)
    ev = ev[ev.row_class.isin(["video", "removed", "music"])]
    if ev.empty:
        say("No watch entries at all. Check that YouTube History is ON at myactivity.google.com "
            "(Activity controls > YouTube History), then export again.")
        return {"verdict": "empty"}

    local = ev.time_local.dt.tz_localize(None)
    months = pd.period_range(local.min().to_period("M"), local.max().to_period("M"), freq="M")
    counts = local.dt.to_period("M").value_counts().reindex(months, fill_value=0)
    # gap = a month far below its neighbours (rolling median of 7 months, centred)
    med = counts.rolling(7, center=True, min_periods=3).median()
    gaps = [str(m) for m, v in counts.items() if v == 0 or (med[m] > 20 and v < 0.1 * med[m])]
    first, last = ev.time_local.min(), ev.time_local.max()
    removed_share = (ev.row_class == "removed").mean()

    say(f"History covers {first:%d %b %Y} to {last:%d %b %Y} ({len(months)} months, {len(ev):,} watch entries)")
    say(f"  median per month: {int(counts.median()):,}   busiest month: {int(counts.max()):,}   quietest: {int(counts.min()):,}")
    say(f"  removed/private videos: {removed_share:.0%} of entries (5 to 20% is normal for older history)")
    if gaps:
        say(f"  POSSIBLE GAPS in: {', '.join(gaps[:12])}{' ...' if len(gaps) > 12 else ''}")
        say("  These months have almost no entries. Either you didn't watch, history was paused,")
        say("  or the export missed them. If that's unexpected, request a fresh Takeout export.")
    else:
        say("  No suspicious gaps between months.")
    say("  Check: is the start date roughly when you started using YouTube on this account?")
    say("  If it starts much later, auto-delete may be on (myactivity.google.com > YouTube History).")
    verdict = "gaps" if gaps else "ok"
    return {"verdict": verdict, "gaps": gaps, "first": str(first.date()), "last": str(last.date()), "months": len(months)}
