"""
script_engine.py - turn a computed topic into a gated Reel script and caption.

  1. Claude (Anthropic API) drafts 5 hooks, a 25-35s looping beat script and caption copy.
     It never types a number: it writes {{fact_key}} placeholders, which code fills with
     values from src/math_models.py. Any raw digit is a rejection.
  2. Hooks are scored with hookscore.py; the best one with score >= 75 and no dealbreakers
     becomes beat 1 (ties broken by what performed best in data/performance_memory.json).
  3. The script is humanized (humanize.py), then must pass beats.py and detect.py; the
     caption must pass caption.py. Failures go back to Claude as a rewrite request,
     up to 3 rewrites.
  4. With no API key (or after 3 failed rewrites) the model's built-in script from
     math_models.py is used. It goes through the same gates.

CLI:  python -m src.script_engine --topic rent-vs-buy-400k [--source builtin|llm|auto]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field

from src import gates
from src.math_models import ModelResult, run_topic

ROOT = gates.ROOT
MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-opus-5-5")
MAX_REWRITES = 3


def load_json(rel, default=None):
    path = os.path.join(ROOT, rel)
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_voice():
    with open(os.path.join(ROOT, "config", "voice.md"), encoding="utf-8") as fh:
        return fh.read()


@dataclass
class Draft:
    hooks: list                     # placeholder text
    beats: list                     # [{"text", "scene", "reveal"}] placeholder text; beats[0] is replaced by the chosen hook
    caption_first_line: str
    caption_body: str
    source: str


@dataclass
class ScriptPackage:
    topic_id: str
    source: str
    attempts: int
    hook: dict
    hooks_scored: list
    beats: list                     # filled text + scene + reveal
    script_text: str
    caption: str
    gates: dict
    feedback_history: list = field(default_factory=list)

    def as_dict(self):
        return self.__dict__


# --------------------------------------------------------------------------- caption


def build_caption(first_line: str, body: str, topic: dict, result: ModelResult, offers: dict) -> str:
    offer = offers["offers"][topic["offer"]]
    disc = offers["disclosure"]
    referral = offer.get("referral")
    first = first_line.strip()
    if referral:
        first = f"{first} {disc['caption_tag']}"     # disclosure lands before "... more"
    parts = [first, "", body.strip(), "",
             "Assumptions: " + "; ".join(result.assumptions) + ".",
             disc["educational_line"], "",
             offer["cta_line"]]
    if referral:
        parts.append(disc["caption_line"].replace("#ad ", "").format(referral_name=referral["category"]))
    parts += ["", " ".join(topic["hashtags"][: gates.HASHTAG_MAX - (1 if referral else 0)])]
    return "\n".join(parts).strip() + "\n"


# --------------------------------------------------------------------------- evaluation


def evaluate(draft: Draft, topic: dict, result: ModelResult, offers: dict, memory: dict) -> dict:
    """Run every gate. Returns dict(ok, problems, package_parts...)."""
    facts = result.facts
    problems = []
    keyword = topic["offer"]

    # --- placeholders and raw digits (the writer may not invent numbers)
    texts = draft.hooks + [b["text"] for b in draft.beats] + [draft.caption_first_line or "", draft.caption_body]
    for t in texts:
        unk = gates.unknown_placeholders(t, facts)
        if unk:
            problems.append(f"unknown placeholder(s) {unk} in: \"{t}\". Use only the listed fact keys.")
        raw = gates.raw_digits_outside_placeholders(t)
        if raw:
            problems.append(f"typed number(s) {raw} in: \"{t}\". Every number must be a {{{{placeholder}}}}.")
    for b in draft.beats:
        if b["scene"] not in result.scenes:
            problems.append(f"unknown scene \"{b['scene']}\"; use one of {list(result.scenes)}")
    if problems:
        return {"ok": False, "problems": problems}

    # --- hooks
    scored = []
    weights = (memory or {}).get("hook_formula_weights", {})
    for h in draft.hooks:
        s = gates.score_hook(gates.fill(h, facts))
        s["template"] = h
        s["rank_score"] = s["score"] + weights.get(s["formula"], 0.0)
        scored.append(s)
    passing = sorted([s for s in scored if s["passes"]], key=lambda s: -s["rank_score"])
    if not passing:
        best = max(scored, key=lambda s: s["score"])
        problems.append("no hook scored >= 75 without dealbreakers. Best was "
                        f"{best['score']} (\"{best['hook']}\", weakest check "
                        f"{min(best['checks'], key=best['checks'].get)}). Hooks need: 5-12 words "
                        "(and <= 8 words to fit 3 seconds), two numbers, a stake word (cost, not, "
                        "stop, lose...), the number in the first 4 words, and 'you'/'your'.")
        return {"ok": False, "problems": problems, "hooks_scored": scored}

    # Prefer hooks that fit the 3-second window; then try each passing hook in rank order and
    # keep the first one whose full script (loop, length, detect) also passes.
    def words(t):
        return len(gates.ig_beats.words(t))
    fitting = [s for s in passing if words(s["hook"]) / (gates.WPM / 60) <= gates.HOOK_MAX_S]
    candidates = fitting + [s for s in passing if s not in fitting]
    first_fail = None
    for chosen in candidates:
        res = _script_gates(chosen, draft, topic, result, offers)
        if not res["problems"]:
            break
        first_fail = first_fail or res
    else:
        res = first_fail
        chosen = candidates[0]
    problems += res["problems"]
    script, filled, hum, beat_report, det, caption, cap_report, bad_nums, bad_cap = (
        res["script"], res["filled"], res["hum"], res["beat_report"], res["det"], res["caption"],
        res["cap_report"], res["bad_nums"], res["bad_cap"])

    return {
        "ok": not problems,
        "problems": problems,
        "hook": chosen,
        "hooks_scored": scored,
        "beats": filled,
        "script": script,
        "caption": caption,
        "gates": {
            "hook": {"score": chosen["score"], "verdict": chosen["verdict"], "flags": chosen["flags"],
                     "formula": chosen["formula"], "ok": chosen["passes"]},
            "beats": {k: v for k, v in beat_report.items() if k != "analysis"} |
                     {"beats": beat_report["analysis"]["beats"] if beat_report["analysis"] else [],
                      "notes": beat_report["analysis"]["notes"] if beat_report["analysis"] else []},
            "humanize": {"changes": sum(h["count"] for k in ("invisible", "typographic", "lexical")
                                        for h in hum[k]),
                         "structures": hum["structures"]},
            "detect": det,
            "spoken": res["spoken"],
            "caption": {k: v for k, v in cap_report.items() if k != "analysis"} |
                       {"checks": cap_report["analysis"]["checks"],
                        "first_line_chars": len(caption.split("\n")[0])},
            "numbers": {"ok": not bad_nums and not bad_cap, "untraceable": bad_nums + bad_cap},
        },
    }


def _script_gates(chosen, draft, topic, result, offers):
    facts = result.facts
    problems = []
    beats = [dict(b) for b in draft.beats]
    beats[0]["text"] = chosen["template"]
    filled = [dict(b, text=gates.fill(b["text"], facts)) for b in beats]
    raw_script = "\n".join(b["text"] for b in filled)

    # humanize, then the script gates run on the humanized text
    script, hum = gates.humanize_script(raw_script)
    lines = [l for l in script.splitlines() if l.strip()]
    if len(lines) != len(filled):
        problems.append("humanize changed the line structure; keep one beat per line")
    else:
        for b, l in zip(filled, lines):
            b["text"] = l.strip()
    if hum["structures"]:
        problems += [f"structural tell \"{s['name']}\": {s['fix']}" for s in hum["structures"]]
    bad_nums = gates.numbers_verified(script, facts)
    if bad_nums:
        problems.append(f"numbers not traceable to the math model: {bad_nums}")
    beat_report = gates.check_beats(script)
    problems += beat_report["problems"]
    spoken = gates.check_spoken([b["text"] for b in filled])
    problems += spoken["problems"]
    det = gates.check_detect(script)
    problems += det["problems"]

    # caption
    cap_first = gates.fill(draft.caption_first_line or chosen["template"], facts)
    cap_body = gates.fill(draft.caption_body, facts)
    caption = build_caption(cap_first, cap_body, topic, result, offers)
    caption, _ = gates.humanize_script(caption)
    caption += "\n"
    bad_cap = gates.numbers_verified(cap_first + "\n" + cap_body, facts)
    if bad_cap:
        problems.append(f"caption numbers not traceable to the math model: {bad_cap}")
    cap_report = gates.check_caption(caption, topic["offer"])
    problems += cap_report["problems"]
    return dict(problems=problems, script=script, filled=filled, hum=hum, beat_report=beat_report, spoken=spoken,
                det=det, caption=caption, cap_report=cap_report, bad_nums=bad_nums, bad_cap=bad_cap)


# --------------------------------------------------------------------------- writers


def builtin_draft(topic: dict, result: ModelResult) -> Draft:
    first = None                      # None = use the hook that wins the scoring
    body = ("Every number here comes from the spreadsheet in the video, so you can check each cell. "
            "Swap in your own inputs and the math updates.")
    return Draft(hooks=list(result.hooks), beats=[dict(b) for b in result.story],
                 caption_first_line=first, caption_body=body, source="builtin")


SCHEMA = {
    "type": "object",
    "properties": {
        "hooks": {"type": "array", "items": {"type": "string"}},
        "beats": {"type": "array", "items": {
            "type": "object",
            "properties": {"text": {"type": "string"}, "scene": {"type": "string"},
                           "reveal": {"type": "integer"}},
            "required": ["text", "scene", "reveal"], "additionalProperties": False}},
        "caption_first_line": {"type": "string"},
        "caption_body": {"type": "string"},
    },
    "required": ["hooks", "beats", "caption_first_line", "caption_body"],
    "additionalProperties": False,
}


def _scene_menu(result: ModelResult) -> str:
    lines = []
    for sid, s in result.scenes.items():
        items = s.get("rows") or s.get("items") or s.get("steps") or []
        if s["type"] == "waterfall":
            items = [s["start_key"]] + s["steps"] + [s["end_key"]]
        if s["type"] == "line":
            items = [x["name"] for x in s["series"]]
        if s["type"] == "big":
            items = [s["key"]]
        desc = ", ".join(f"{i + 1}={k}" for i, k in enumerate(items))
        lines.append(f"- {sid} ({s['type']}, \"{s.get('title', '')}\"): reveal 1..{max(len(items), 1)} shows [{desc}]")
    return "\n".join(lines)


def build_prompt(topic: dict, result: ModelResult, offers: dict, memory: dict) -> tuple[str, str]:
    offer = offers["offers"][topic["offer"]]
    facts = "\n".join(f"- {{{{{k}}}}} = {f.display}  ({f.label})" for k, f in result.facts.items())
    top = (memory or {}).get("top_hooks", [])[:5]
    perf = ""
    if top:
        perf = ("\nHooks that outperformed on this account (outlier multiple over the account median); "
                "learn from their shape, do not copy them:\n" +
                "\n".join(f"- {h['hook']}  ({h['outlier_multiple']}x, formula: {h.get('formula', '?')})" for h in top))
    weak = (memory or {}).get("weak_formulas", [])
    if weak:
        perf += "\nHook formulas that underperformed here: " + ", ".join(weak)
    system = (
        "You write Instagram Reel voiceover scripts for a faceless personal-finance math account. "
        "The account's voice guide follows. Follow it exactly.\n\n" + load_voice() +
        "\n\nHard rules:\n"
        "1. Never type a digit or a spelled-out quantity. Every number is a {{placeholder}} from the "
        "fact list. Allowed literal tokens: 401(k), 1099, W-2.\n"
        "2. Educational worked example only. No product, fund, stock or crypto recommendations, no "
        "guarantees, no 'get rich' language. Say 'example' when a rate or price is an assumption.\n"
        "3. Each hook: 5 to 8 words, says 'you' or 'your', puts a placeholder number in its first four "
        "words, contains a second number, and has a stake word (cost, not, lose, stop, only, never...). "
        "No greeting, no 'stop scrolling', no 'in this video', no emoji, no hashtags.\n"
        "4. Script: 9 to 12 beats, one beat per array item, 3 to 11 words each, 50 to 65 written words total. "
        "Beat 1 is the hook (it will be replaced by the best-scoring hook). Mix very short sentences "
        "(exactly 3 words; 1-2 word fragments are not counted) with longer ones (10 to 11 words), and avoid 5-8 word sentences. Use contractions (you're, that's, it's). "
        "Speak to 'you'. No em dashes. Never end a sentence list as 'X, Y, and Z.'\n"
        f"4b. Read aloud with every number spoken in full, the whole script must be "
        f"{gates.SPOKEN_MIN_WORDS} to {gates.SPOKEN_MAX_WORDS} words: '$3,305' is six spoken words, '6.5%' is four. Say only the "
        "four or five numbers that carry the story; the spreadsheet on screen shows every other cell.\n"
        f"5. The last beat is the only call to action: 'Comment {offer['keyword']} ...' and it must "
        "repeat a word from the hook so the video loops. Never say follow, save, share or link in bio.\n"
        "6. Each beat picks a scene id and a reveal count from the scene menu so the picture changes "
        "with the words. Consecutive beats on the same sheet should increase reveal.\n"
        "7. caption_first_line: under 110 characters, contains a placeholder number, no hashtags, "
        "no questions to the audience. caption_body: 2 short sentences explaining what the math shows; "
        "no call to action, no hashtags, no links.\n"
        "Return only the JSON object."
    )
    user = (
        f"Topic: {topic['title']}\nAudience: {topic['audience']}\n"
        f"Comment keyword: {offer['keyword']} (sends: {offer['product']})\n\n"
        f"Facts (calculated in code; use the placeholders):\n{facts}\n\n"
        f"Assumptions (shown on screen and in the caption):\n- " + "\n- ".join(result.assumptions) +
        f"\n\nScene menu:\n{_scene_menu(result)}\n{perf}\n\n"
        "Write 5 hook options, the beats, and the caption copy."
    )
    return system, user


class ClaudeWriter:
    """Drafts and rewrites through the Anthropic Messages API."""

    def __init__(self):
        import anthropic  # imported lazily so dry runs need no SDK
        self.anthropic = anthropic
        self.client = anthropic.Anthropic()
        self.messages = []
        self.system = ""

    def _call(self) -> dict:
        resp = self.client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=self.system,
            messages=self.messages,
            output_config={"effort": "medium",
                           "format": {"type": "json_schema", "schema": SCHEMA}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if resp.stop_reason == "refusal":
            cat = getattr(resp.stop_details, "category", None) if resp.stop_details else None
            raise RuntimeError(f"model refused (category {cat})")
        if resp.stop_reason == "max_tokens":
            raise RuntimeError("response hit max_tokens")
        # keep the full content (thinking blocks included) for the rewrite turn
        self.messages.append({"role": "assistant", "content": resp.content})
        text = next(b.text for b in resp.content if b.type == "text")
        return json.loads(text)

    def draft(self, topic, result, offers, memory) -> Draft:
        self.system, user = build_prompt(topic, result, offers, memory)
        self.messages = [{"role": "user", "content": user}]
        return self._to_draft(self._call())

    def rewrite(self, problems: list) -> Draft:
        fb = ("Your draft failed these automated checks. Fix every one and return the full JSON "
              "again:\n- " + "\n- ".join(problems))
        self.messages.append({"role": "user", "content": fb})
        return self._to_draft(self._call())

    @staticmethod
    def _to_draft(d) -> Draft:
        return Draft(hooks=d["hooks"][:5], beats=d["beats"], caption_first_line=d["caption_first_line"],
                     caption_body=d["caption_body"], source="llm")


# --------------------------------------------------------------------------- orchestration


def _package(topic, ev, draft, attempts, history) -> ScriptPackage:
    return ScriptPackage(topic_id=topic["id"], source=draft.source, attempts=attempts, hook=ev["hook"],
                         hooks_scored=ev["hooks_scored"], beats=ev["beats"], script_text=ev["script"],
                         caption=ev["caption"], gates=ev["gates"], feedback_history=history)


def generate(topic: dict, source: str = "auto", log=print) -> tuple[ScriptPackage, ModelResult]:
    result = run_topic(topic)
    offers = load_json("config/offers.json")
    memory = load_json("data/performance_memory.json", {})
    use_llm = source == "llm" or (source == "auto" and (os.environ.get("ANTHROPIC_API_KEY")
                                                         or os.environ.get("ANTHROPIC_AUTH_TOKEN")))
    history = []
    if use_llm:
        try:
            writer = ClaudeWriter()
            draft = writer.draft(topic, result, offers, memory)
            for attempt in range(1, MAX_REWRITES + 2):
                ev = evaluate(draft, topic, result, offers, memory)
                if ev["ok"]:
                    log(f"[script] LLM draft passed all gates on attempt {attempt}")
                    return _package(topic, ev, draft, attempt, history), result
                history.append({"attempt": attempt, "problems": ev["problems"]})
                log(f"[script] attempt {attempt} failed {len(ev['problems'])} check(s): {ev['problems'][:3]}")
                if attempt > MAX_REWRITES:
                    break
                draft = writer.rewrite(ev["problems"])
        except Exception as e:                      # API down, refusal, bad JSON...
            if source == "llm":
                raise
            history.append({"attempt": "llm", "problems": [f"LLM unavailable: {e}"]})
            log(f"[script] LLM path failed ({e}); using the built-in script")
        if source == "llm":
            raise RuntimeError(f"LLM drafts failed the gates after {MAX_REWRITES} rewrites: {history[-1]}")
        log("[script] falling back to the built-in script")
    draft = builtin_draft(topic, result)
    ev = evaluate(draft, topic, result, offers, memory)
    if not ev["ok"]:
        raise RuntimeError(f"built-in script for {topic['id']} failed the gates: {ev['problems']}")
    return _package(topic, ev, draft, 1, history), result


def find_topic(topic_id):
    for t in load_json("data/topics.json")["topics"]:
        if t["id"] == topic_id:
            return t
    raise SystemExit(f"unknown topic {topic_id}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--topic", required=True)
    ap.add_argument("--source", default="auto", choices=["auto", "llm", "builtin"])
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    pkg, _ = generate(find_topic(args.topic), args.source, log=lambda m: print(m, file=sys.stderr))
    if args.json:
        print(gates.to_json(pkg.as_dict()))
        return
    print(pkg.script_text, "\n\n---\n", pkg.caption)
    g = pkg.gates
    print(f"hook {g['hook']['score']} ({g['hook']['formula']}), ~{g['beats']['total_seconds']}s, "
          f"detect {g['detect']['verdict']} {g['detect']['human_score']}, caption {g['caption']['verdict']}")


if __name__ == "__main__":
    main()
