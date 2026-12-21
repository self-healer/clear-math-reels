"""
pipeline.py - one daily run: pick a topic -> checked script -> render -> verify -> publish -> log.

    python -m src.pipeline --dry-run                 # ElevenLabs voice (flite if no key), no uploads, no posting
    python -m src.pipeline                           # PUBLISH_MODE decides (dry_run unless "live")
    python -m src.pipeline --topic hysa-15k --dry-run

Writes (committed back to main by the workflow):
    data/history.json              one line per run: topic, model, hook, formula, media id
    data/runs/<run_id>.json        script, every gate report, render report, publish record
    logs/<date>.log                the run log
The video itself stays in out/<run_id>/ (uploaded as a workflow artifact, git-ignored).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import sys
import traceback

from src import script_engine
from src.publish import publish, publish_mode
from src.render import render as renderer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HISTORY = os.path.join(ROOT, "data", "history.json")
AVOID_RECENT = 20


def _load(path, default):
    if not os.path.exists(path):
        return default
    with open(path) as fh:
        return json.load(fh)


def _dump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(obj, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def pick_topic(topics: list, history: list, memory: dict, day: dt.date, mode: str | None = None) -> dict:
    """Weighted by past performance (topic and math-model weights from the weekly audit),
    never one of the last AVOID_RECENT topics while others remain. Seeded by the date, so a
    re-run on the same day picks the same topic. Only runs in the same publish mode count, so
    dry runs never use up topics for live posting."""
    if mode:
        history = [h for h in history if h.get("mode", mode) == mode]
    recent = [h["topic_id"] for h in history[-AVOID_RECENT:]]
    pool = [t for t in topics if t["id"] not in recent]
    if not pool:                       # everything ran recently: take the least recently used
        last = {h["topic_id"]: i for i, h in enumerate(history)}
        pool = sorted(topics, key=lambda t: last.get(t["id"], -1))[:5]
    tw, mw = memory.get("topic_weights", {}), memory.get("model_weights", {})
    weights = [tw.get(t["id"], 1.0) * mw.get(t["model"], 1.0) for t in pool]
    return random.Random(day.toordinal()).choices(pool, weights=weights, k=1)[0]


class Log:
    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.fh = open(path, "a")

    def __call__(self, msg):
        line = f"{dt.datetime.now(dt.timezone.utc).strftime('%H:%M:%S')} {msg}"
        print(line, flush=True)
        self.fh.write(line + "\n")
        self.fh.flush()


def run(dry_run: bool, topic_id: str | None, source: str, theme: str | None) -> int:
    day = dt.datetime.now(dt.timezone.utc).date()
    log = Log(os.path.join(ROOT, "logs", f"{day.isoformat()}.log"))
    mode = publish_mode(dry_run)
    render_dry = dry_run or mode == "dry_run"
    topics = script_engine.load_json("data/topics.json")["topics"]
    history = _load(HISTORY, [])
    memory = _load(os.path.join(ROOT, "data", "performance_memory.json"), {})
    topic = script_engine.find_topic(topic_id) if topic_id else pick_topic(topics, history, memory, day, mode)
    run_id = f"{day.isoformat()}_{topic['id']}"
    voice = renderer.voice_engine()
    log(f"[run] {run_id}  publish={mode}  voice={voice}")

    if mode == "live" and voice != "elevenlabs":
        log("[run] refusing: PUBLISH_MODE=live needs ELEVENLABS_API_KEY; reels are only posted with the ElevenLabs voice")
        return 2

    record = {"run_id": run_id, "date": day.isoformat(), "topic": topic, "mode": mode}
    try:
        if source == "auto" and render_dry and not (os.environ.get("ANTHROPIC_API_KEY")
                                                    or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
            source = "builtin"
        pkg, result = script_engine.generate(topic, source=source, log=log)
        g = pkg.gates
        log(f"[script] source={pkg.source} hook {g['hook']['score']} ({g['hook']['formula']}) "
            f"\"{pkg.hook['hook']}\"; spoken {g['spoken']['spoken_words']} words ~{g['spoken']['est_seconds']}s; detect {g['detect']['verdict']}; "
            f"caption {g['caption']['verdict']}; numbers traced {g['numbers']['ok']}")
        record["script"] = pkg.as_dict()
        record["math"] = {"facts": {k: {"value": f.value, "display": f.display, "label": f.label,
                                        "formula": f.formula} for k, f in result.facts.items()},
                          "assumptions": result.assumptions}

        out_dir = os.path.join(ROOT, "out", run_id)
        rep = renderer.render(pkg, result, topic, out_dir, dry_run=render_dry, theme=theme, log=log)
        record["render"] = rep
        if not rep["ok"]:
            raise RuntimeError("render verification failed: " +
                               ", ".join(k for k, ok in rep["checks"].items() if not ok))
        with open(os.path.join(out_dir, "caption.txt"), "w") as fh:
            fh.write(pkg.caption)

        record["publish"] = publish(rep["path"], pkg.caption.strip(), topic["offer"], mode, log=log)
        status = 0
    except SystemExit as e:                      # publish refusals
        record["error"] = str(e)
        log(f"[run] stopped: {e}")
        status = 3
    except Exception as e:
        record["error"] = f"{type(e).__name__}: {e}"
        record["traceback"] = traceback.format_exc()
        log(f"[run] FAILED: {record['error']}")
        status = 1

    _dump(os.path.join(ROOT, "data", "runs", f"{run_id}.json"), record)
    pub = record.get("publish", {})
    history.append({"date": day.isoformat(), "run_id": run_id, "topic_id": topic["id"], "model": topic["model"],
                    "offer": topic["offer"], "hook": record.get("script", {}).get("hook", {}).get("hook"),
                    "formula": record.get("script", {}).get("hook", {}).get("formula"),
                    "mode": mode, "status": pub.get("status", "failed" if status else None),
                    "media_id": pub.get("media_id"), "permalink": pub.get("permalink")})
    _dump(HISTORY, history)
    log(f"[run] done status={status} record=data/runs/{run_id}.json")
    return status


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="no upload, no posting (voice is still ElevenLabs when a key is set)")
    ap.add_argument("--topic")
    ap.add_argument("--source", default="auto", choices=["auto", "llm", "builtin"])
    ap.add_argument("--theme", choices=["light", "dark"])
    a = ap.parse_args()
    sys.exit(run(a.dry_run, a.topic, a.source, a.theme))


if __name__ == "__main__":
    main()
