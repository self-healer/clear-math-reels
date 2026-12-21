"""
timeline.py - turn a checked script + math model + voice timing into the JSON the
renderer draws (window.TIMELINE in template.html).

Every on-screen number comes from ModelResult.facts (value + display string computed in
src/math_models.py). Sheet formulas are resolved from symbolic `{key}` references to real
cell references (B2, B3, ...) for the scene they appear in.

Visual rhythm: a "visual event" is a beat start (scene cut / new rows / new bars), or a
pulse when the voice says a number that is on screen (the cell gets focus in the
formula bar). If any stretch would go longer than MAX_GAP_S without one, a pulse on the
next on-screen fact is inserted, so the picture changes at least every 3 seconds.
"""

from __future__ import annotations

import re

MAX_GAP_S = 3.0


def _scene_keys(scene: dict) -> list:
    t = scene["type"]
    if t == "sheet":
        return list(scene["rows"])
    if t == "bars":
        return list(scene["items"])
    if t == "waterfall":
        return [scene["start_key"], *scene["steps"], scene["end_key"]]
    if t == "big":
        return [scene["key"]] + ([scene["sub_key"]] if scene.get("sub_key") else [])
    if t == "line":
        return [scene["target_key"]] if scene.get("target_key") else []
    return []


def resolve_formula(formula: str, rows: list, facts) -> str:
    if not formula:
        return ""
    ref = {k: f"B{i + 2}" for i, k in enumerate(rows)}

    def sub(m):
        k = m.group(1)
        if k in ref:
            return ref[k]
        f = facts.get(k)
        return f.display.replace("$", "").replace(",", "") if f else k
    return re.sub(r"\{(\w+)\}", sub, formula)


def _norm(s: str) -> str:
    return re.sub(r"[^0-9a-z.]", "", s.lower())


def build(topic: dict, pkg, result, words_per_beat: list, voice: dict, theme: str, offers: dict) -> dict:
    facts = result.facts
    scenes = {}
    for name, s in result.scenes.items():
        s = dict(s)
        if s["type"] == "sheet":
            s["formulas"] = {k: resolve_formula(facts[k].formula, s["rows"], facts) for k in s["rows"]}
            s["total_last"] = s.get("total_last", True)
        scenes[name] = s

    spans = voice["spans"]
    duration = voice["video_seconds"]
    beats = []
    for i, (b, span, words) in enumerate(zip(pkg.beats, spans, words_per_beat)):
        start = 0.0 if i == 0 else spans[i][0] - 0.07           # cut lands just before the word
        end = spans[i + 1][0] - 0.07 if i + 1 < len(spans) else duration
        beats.append({"start": round(start, 3), "end": round(end, 3), "scene": b["scene"],
                      "reveal": b["reveal"], "text": b["text"], "words": words})

    # events: beat starts + pulses where a spoken word is the display string of an on-screen fact
    events = [{"t": b["start"], "kind": "beat", "key": None} for b in beats]
    for b in beats:
        keys = _scene_keys(scenes[b["scene"]])
        by_display = {_norm(facts[k].display): k for k in keys if k in facts}
        for w in b["words"]:
            k = by_display.get(_norm(w["w"]))
            if k:
                events.append({"t": w["start"], "kind": "pulse", "key": k})
    events.sort(key=lambda e: e["t"])

    # fill gaps > MAX_GAP_S with pulses on facts that are on screen
    inserted = 0
    changed = True
    while changed:
        changed = False
        times = [e["t"] for e in events] + [duration]
        for a, z in zip(times, times[1:]):
            if z - a > MAX_GAP_S:
                t = a + min(MAX_GAP_S - 0.2, (z - a) / 2)
                bi = max(i for i, b in enumerate(beats) if b["start"] <= t)
                keys = _scene_keys(scenes[beats[bi]["scene"]])
                if scenes[beats[bi]["scene"]]["type"] in ("sheet", "bars", "waterfall"):
                    keys = keys[:max(1, beats[bi]["reveal"])]
                key = keys[(inserted + bi) % len(keys)] if keys else None
                events.append({"t": round(t, 3), "kind": "tick", "key": key})
                events.sort(key=lambda e: e["t"])
                inserted += 1
                changed = True
                break
    times = [e["t"] for e in events] + [duration]
    max_gap = max(z - a for a, z in zip(times, times[1:]))

    offer = offers["offers"][topic["offer"]]
    # on screen: one small, faint line. The full assumptions and disclosures are in the caption.
    footnote = offers["disclosure"].get("screen_line", "Educational example, not financial advice. Assumptions in caption.")
    return {
        "theme": theme,
        "title": topic["title"],
        "footnote": footnote,
        "cta": {"keyword": topic["offer"], "short": offer.get("short", offer["product"])},
        "facts": {k: {"value": f.value, "display": f.display, "label": f.label} for k, f in facts.items()},
        "scenes": scenes,
        "beats": beats,
        "events": events,
        "duration": duration,
        "stats": {"visual_events": len(events), "inserted_ticks": inserted, "max_visual_gap_s": round(max_gap, 3),
                  "beat_seconds": [round(b["end"] - b["start"], 3) for b in beats]},
    }
