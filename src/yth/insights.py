"""Step 6: turn the tables into one data blob for the dashboard.

The "year" is the latest 12 months in your export. Hours are NOT fixed here:
the dashboard gets each topic's video lengths, so your completion sliders can
recompute hours live. Python only prints totals at your current settings.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from .common import Paths, load_config, say

UNCAT = "Uncategorized"
HINGLISH = re.compile(r"\b(hai|hain|kya|kaise|kyun|nahi|nahin|mein|aur|bhi|kar|karo|yeh|woh|sabse|paise|bhai|"
                      r"kaun|kitna|ho|gaya|raha|rahe|wala|wale|apna|apne|ke|ki|ka|ko|se)\b", re.I)
# words that almost never appear in English titles, so one is enough
HINGLISH_STRONG = {"hai", "hain", "kya", "kaise", "kyun", "nahi", "nahin", "mein", "bhai", "sabse", "kitna", "paise", "wala", "wale"}
DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def credit(durations, p, cap_min):
    d = np.asarray(durations, dtype=float)
    return float(np.minimum(p * d, cap_min * 60).sum() / 3600)


def language_of(title: str, lang) -> str:
    if DEVANAGARI.search(title or "") or str(lang or "").startswith("hi"):
        return "Hindi"
    words = HINGLISH.findall(title or "")
    if len(words) >= 2 or any(w.lower() in HINGLISH_STRONG for w in words):
        return "Hinglish"
    return "English & other"


def run(paths: Paths) -> dict:
    cfg = load_config()
    wt = cfg.get("watchtime", {})
    p_default = float(wt.get("default_completion", 0.7))
    cap = float(wt.get("cap_minutes", 90))
    p_topic = {k: float(v) for k, v in (wt.get("completion") or {}).items()}

    ev = pd.read_parquet(paths.enriched)
    cats = pd.read_parquet(paths.categories) if paths.categories.exists() else None
    has_hours = ev["duration_sec"].notna().any()

    end = ev.time_local.max()
    start = end - pd.Timedelta(days=365)
    yr = ev[ev.time_local > start].copy()                     # every watch in the window
    lf = yr[~yr.is_short & ~yr.is_stream]
    first_view = lf.sort_values("time_utc").drop_duplicates("video_id")
    if cats is not None:
        first_view = first_view.merge(cats[["video_id", "topic"]], on="video_id", how="left")
    if "topic" not in first_view:
        first_view["topic"] = UNCAT
    first_view["topic"] = first_view["topic"].fillna(UNCAT)
    first_view["dur"] = pd.to_numeric(first_view["duration_sec"], errors="coerce")
    known = first_view[first_view.dur.notna() & (first_view.dur > 0)]

    # ---- topics (hours computed live in the browser from these lengths)
    topics = []
    for t, g in first_view.groupby("topic"):
        kd = known[known.topic == t].dur.round().astype(int).tolist()
        p = p_topic.get(t, p_default)
        ch = g.groupby("channel").agg(videos=("video_id", "size")).sort_values("videos", ascending=False)
        if has_hours:
            chh = known[known.topic == t].groupby("channel").dur.apply(lambda d: credit(d, p, cap))
            ch["hours"] = chh.reindex(ch.index).fillna(0).round(1)
            ch = ch.sort_values("hours", ascending=False)
        topics.append({
            "name": t, "videos": int(len(g)), "channels": int(g.channel.nunique()), "p": p, "durations": kd,
            "hours": round(credit(kd, p, cap), 1) if has_hours else None,
            "monthly": [int(v) for v in g.groupby("year_month").size().reindex(sorted(yr.year_month.unique()), fill_value=0)],
            "top_channels": [{"channel": c, "videos": int(r.videos), "hours": float(r.get("hours", 0) or 0)} for c, r in ch.head(8).iterrows()],
            "top_videos": [{"title": r.title, "channel": r.channel, "id": r.video_id, "dur": int(r.dur) if pd.notna(r.dur) else 0}
                           for r in g.assign(dur=pd.to_numeric(g.duration_sec, errors="coerce")).sort_values("dur", ascending=False).head(8).itertuples()],
        })
    topics.sort(key=lambda x: (x["hours"] if has_hours else x["videos"]), reverse=True)
    topics.sort(key=lambda x: x["name"] == UNCAT)  # keep Uncategorized last

    all_d = known.dur.tolist()
    hours_mid = sum(t["hours"] or 0 for t in topics) if has_hours else None
    hours_low = credit(all_d, 0.5, 60) if has_hours else None
    hours_high = credit(all_d, 1.0, 180) if has_hours else None

    # ---- shorts, estimated separately
    sh = yr[yr.is_short]
    sh_d = pd.to_numeric(sh.duration_sec, errors="coerce").fillna(30).clip(upper=180)
    shorts_hours = float((sh_d * p_default).sum() / 3600) if has_hours else None
    by_hour = yr.groupby("hour").is_short.mean().reindex(range(24), fill_value=0)

    # ---- channels: loyalty, new, rediscover
    months = sorted(yr.year_month.unique())
    lfc = lf.dropna(subset=["channel"])
    act = lfc.groupby("channel").year_month.nunique()
    vids = lfc.groupby("channel").video_id.nunique()
    loyal = act[vids >= 5].sort_values(ascending=False).head(10)
    before = ev[(ev.time_local <= start) & ~ev.is_short].channel.dropna().unique()
    new = vids[~vids.index.isin(before)].sort_values(ascending=False).head(8)
    last3 = set(months[-3:])
    recent = set(lfc[lfc.year_month.isin(last3)].channel)
    early = lfc[~lfc.year_month.isin(last3)]
    faded = early.groupby("channel").video_id.nunique()
    faded = faded[(faded >= 5) & ~faded.index.isin(recent)].sort_values(ascending=False).head(8)

    # ---- when
    heat = ev.assign(n=1).loc[ev.time_local > start].groupby(["dow", "hour"]).n.sum()
    days = yr.groupby("date").size()
    all_days = pd.date_range(start.normalize() + pd.Timedelta(days=1), end.normalize(), freq="D").strftime("%Y-%m-%d")
    day_counts = [int(days.get(d, 0)) for d in all_days]

    # ---- sessions: watches within 30 min of each other
    s = yr.sort_values("time_utc")
    sid = (s.time_utc.diff().dt.total_seconds().fillna(1e9) > 1800).cumsum()
    sizes = s.groupby(sid).size()
    big = sizes.sort_values(ascending=False).head(5)
    binges = [{"n": int(n), "date": s[sid == k].time_local.min().strftime("%d %b %Y"),
               "mins": int((s[sid == k].time_utc.max() - s[sid == k].time_utc.min()).total_seconds() // 60)} for k, n in big.items()]
    late = s[s.hour.isin([0, 1, 2, 3])]
    late_chains = int((late.groupby(sid.loc[late.index]).size() >= 5).sum())

    # ---- freshness: age of a long-form video when you first watched it
    fv = first_view.copy()
    fv["pub"] = pd.to_datetime(fv.published_at, utc=True, errors="coerce")
    age = (fv.time_utc - fv.pub).dt.days.dropna().clip(lower=0)
    fresh = [("within a week", (age <= 7).sum()), ("within a month", ((age > 7) & (age <= 30)).sum()),
             ("1 to 6 months", ((age > 30) & (age <= 180)).sum()), ("6 months to 2 years", ((age > 180) & (age <= 730)).sum()),
             ("older than 2 years", (age > 730).sum())]

    # ---- language mix
    lang = first_view.apply(lambda r: language_of(r.title, r.default_lang), axis=1).value_counts()

    # ---- repeats
    rep = lf[~lf.get("norepeat", False)].groupby("video_id").size().sort_values(ascending=False)
    rep = rep[rep > 2].head(8)
    meta = lf.drop_duplicates("video_id").set_index("video_id")
    repeats = [{"n": int(n), "title": meta.loc[v].title, "channel": meta.loc[v].channel, "id": v} for v, n in rep.items()]

    data = {
        "range": f"{start + pd.Timedelta(days=1):%d %b %Y} to {end:%d %b %Y}",
        "timezone": str(ev.time_local.dt.tz), "has_hours": bool(has_hours), "cap_min": cap, "p_default": p_default,
        "totals": {"watches": int(len(yr)), "longform": int(len(first_view)), "shorts": int(len(sh)),
                   "channels": int(yr.channel.nunique()), "active_days": int((np.array(day_counts) > 0).sum()),
                   "hours_mid": hours_mid, "hours_low": hours_low, "hours_high": hours_high, "shorts_hours": shorts_hours},
        "topics": topics,
        "peak_hour": int(yr.groupby("hour").size().idxmax()),
        "hourly": [int(v) for v in yr.groupby("hour").size().reindex(range(24), fill_value=0)],
        "heat": [[h, d, int(heat.get((d, h), 0))] for d in range(7) for h in range(24)],
        "days": day_counts, "day_labels": [all_days[0], all_days[-1]],
        "months": months, "monthly_watches": [int(v) for v in yr.groupby("year_month").size().reindex(months, fill_value=0)],
        "shorts_by_hour": [round(float(v) * 100) for v in by_hour],
        "loyal": [{"channel": c, "months": int(m), "of": len(months)} for c, m in loyal.items()],
        "new_channels": [{"channel": c, "videos": int(v)} for c, v in new.items()],
        "rediscover": [{"channel": c, "videos": int(v)} for c, v in faded.items()],
        "sessions": {"count": int(len(sizes)), "median": float(sizes.median()), "binges": binges, "late_chains": late_chains},
        "fresh": [{"label": l, "n": int(n)} for l, n in fresh], "fresh_week_pct": round(float((age <= 7).mean() * 100)) if len(age) else None,
        "languages": [{"label": l, "n": int(n)} for l, n in lang.items()],
        "repeats": repeats,
    }
    t = data["totals"]
    say(f"Your year ({data['range']}): {t['longform']:,} long-form videos, {t['shorts']:,} Shorts, {t['channels']:,} channels")
    if has_hours:
        say(f"  estimated long-form hours: about {hours_mid:,.0f} (likely range {hours_low:,.0f} to {hours_high:,.0f})")
        say(f"  estimated Shorts hours: about {shorts_hours:,.0f}")
    say(f"  {len(topics)} topics")
    return data
