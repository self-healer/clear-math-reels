"""
audit.py - weekly Instagram Insights pull -> data/performance_memory.json.

For every Reel from the last LOOKBACK_DAYS: views, reach, saves, shares, likes, comments,
average watch time. Each reel gets an *outlier multiple* (its views over the median views
of the account's reels in the window), and a rank that adds save and share rates:

    rank = outlier_multiple * (1 + 10 * (saves + shares) / max(views, 1))

Reels are joined to data/history.json by media_id so we know which topic, math model,
hook and hook formula made them. The memory then holds:

    top_hooks             best hooks (shown to the script writer as shape examples)
    hook_formula_weights  rank points added to a hook formula when choosing a hook
    weak_formulas         formulas that underperformed (writer is told to avoid them)
    topic_weights / model_weights   multipliers used when picking the next topic

    python -m src.audit                 live (needs IG_USER_ID / IG_ACCESS_TOKEN)
    python -m src.audit --dry-run       uses tests/fixtures/insights_sample.json and only prints
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import statistics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEMORY = os.path.join(ROOT, "data", "performance_memory.json")
HISTORY = os.path.join(ROOT, "data", "history.json")
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "insights_sample.json")
LOOKBACK_DAYS = 90
MIN_AGE_HOURS = 48             # a reel needs two days before its numbers mean much
METRICS = ["views", "reach", "saved", "shares", "likes", "comments", "total_interactions",
           "ig_reels_avg_watch_time"]


def load(path, default):
    if not os.path.exists(path):
        return default
    with open(path) as fh:
        return json.load(fh)


def pull_live(log=print) -> list:
    from src.meta import Graph
    g = Graph()
    now = dt.datetime.now(dt.timezone.utc)
    rows = []
    for m in g.recent_media(limit=100):
        if m.get("media_product_type") != "REELS":
            continue
        ts = dt.datetime.fromisoformat(m["timestamp"].replace("+0000", "+00:00"))
        age_h = (now - ts).total_seconds() / 3600
        if age_h > LOOKBACK_DAYS * 24 or age_h < MIN_AGE_HOURS:
            continue
        ins = g.media_insights(m["id"], METRICS)
        rows.append({"media_id": m["id"], "timestamp": m["timestamp"], "permalink": m.get("permalink"), **ins})
    log(f"[audit] pulled insights for {len(rows)} reels")
    return rows


def rank(rows: list, history: list) -> list:
    by_media = {h.get("media_id"): h for h in history if h.get("media_id")}
    views = [r.get("views") or 0 for r in rows]
    med = statistics.median(views) if views else 0
    out = []
    for r in rows:
        v = r.get("views") or 0
        saves, shares, reach = r.get("saved") or 0, r.get("shares") or 0, r.get("reach") or 0
        mult = round(v / med, 2) if med else 0.0
        h = by_media.get(r["media_id"], {})
        out.append({**r, "outlier_multiple": mult,
                    "save_rate": round(saves / reach, 4) if reach else 0.0,
                    "share_rate": round(shares / reach, 4) if reach else 0.0,
                    "rank": round(mult * (1 + 10 * (saves + shares) / max(v, 1)), 3),
                    "topic_id": h.get("topic_id"), "model": h.get("model"),
                    "hook": h.get("hook"), "formula": h.get("formula")})
    return sorted(out, key=lambda x: -x["rank"])


def _group_weights(ranked: list, field: str, min_n: int = 2) -> dict:
    groups = {}
    for r in ranked:
        if r.get(field):
            groups.setdefault(r[field], []).append(r["rank"])
    return {k: statistics.mean(v) for k, v in groups.items() if len(v) >= min_n}


def build_memory(ranked: list, median_views: float) -> dict:
    known = [r for r in ranked if r.get("hook")]
    formula_mean = _group_weights(known, "formula")
    # +/- up to 8 hook-score points: enough to break ties between passing hooks, never enough
    # to let a hook under the 75 bar through (the bar is checked on the raw score)
    hook_formula_weights = {k: round(max(-8.0, min(8.0, (m - 1.0) * 8)), 2) for k, m in formula_mean.items()}
    weak = sorted(k for k, m in formula_mean.items() if m < 0.8)
    topic_mean = _group_weights(known, "topic_id", 1)
    model_mean = _group_weights(known, "model")
    return {
        "updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "window_days": LOOKBACK_DAYS,
        "reels_scored": len(ranked),
        "median_views": median_views,
        "top_hooks": [{"hook": r["hook"], "formula": r["formula"], "topic_id": r["topic_id"],
                       "outlier_multiple": r["outlier_multiple"], "save_rate": r["save_rate"],
                       "share_rate": r["share_rate"]} for r in known if r["outlier_multiple"] >= 1.0][:10],
        "hook_formula_weights": hook_formula_weights,
        "weak_formulas": weak,
        "topic_weights": {k: round(max(0.5, min(2.0, m)), 3) for k, m in topic_mean.items()},
        "model_weights": {k: round(max(0.5, min(2.0, m)), 3) for k, m in model_mean.items()},
        "leaderboard": [{k: r.get(k) for k in ("media_id", "permalink", "topic_id", "views", "saved", "shares",
                                                "outlier_multiple", "rank")} for r in ranked[:20]],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.dry_run:
        fx = load(FIXTURE, {})
        rows, history = fx["insights"], fx["history"]
        print("[audit] dry run on tests/fixtures/insights_sample.json (sample data, not real results)")
    else:
        rows, history = pull_live(), load(HISTORY, [])
    ranked = rank(rows, history)
    med = statistics.median([r.get("views") or 0 for r in rows]) if rows else 0
    mem = build_memory(ranked, med)
    if a.dry_run:
        print(json.dumps(mem, indent=2))
        return
    with open(MEMORY, "w") as fh:
        json.dump(mem, fh, indent=2)
        fh.write("\n")
    print(f"[audit] wrote {os.path.relpath(MEMORY, ROOT)}: {len(ranked)} reels, median views {med}, "
          f"top: {[(r['topic_id'], r['outlier_multiple']) for r in ranked[:3]]}")


if __name__ == "__main__":
    main()
