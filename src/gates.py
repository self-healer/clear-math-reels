"""
gates.py - the quality gates every script and caption must pass, built on the vendored
instagram-agent-skill checks (vendor/ig_skill). The vendored files are imported as
libraries and left unmodified; the thresholds below are the pipeline's contract.

  HOOK     hookscore.py  score >= 75 and zero dealbreakers
  BEATS    beats.py      hook beat <= 3.0s, every beat <= 4.0s, loop present
  LENGTH   check_spoken  62-85 words with numbers read out (25-35s of ElevenLabs speech)
  HUMAN    humanize.py   applied to the script; zero structural tells left
           detect.py     verdict PASS on the humanized script
  CAPTION  caption.py    first line <= 125 chars, <= 5 hashtags, exactly one ask and it is
                         the keyword comment, no FAIL checks (a TAG PLACEMENT warning is
                         accepted only when it is the #ad disclosure)
  NUMBERS  every number in spoken or caption text is a calculated fact (src/math_models.py)
"""

from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENDOR = os.path.join(ROOT, "vendor", "ig_skill")
if VENDOR not in sys.path:
    sys.path.insert(0, VENDOR)

import beats as ig_beats          # noqa: E402
import caption as ig_caption      # noqa: E402
import detect as ig_detect        # noqa: E402
import hookscore as ig_hookscore  # noqa: E402
import humanize as ig_humanize    # noqa: E402
import swipe as ig_swipe          # noqa: E402

LEX = ig_humanize.load_lexicon(os.path.join(VENDOR, "slop.json"))
FORMULAS = ig_swipe.load_formulas(os.path.join(VENDOR, "hooks.json"))

HOOK_MIN = 75.0
HOOK_MAX_S = 3.0
BEAT_MAX_S = 4.0
LEN_MIN_S, LEN_MAX_S = 25.0, 35.0
WPM = 165
CAPTION_FIRST_LINE = 125
HASHTAG_MAX = 5
# Spoken length with numbers read out in full: beats.py counts "$3,305" as one word, the voice says
# six. Measured in cloud runs, Valerius reads ~2.3-2.4 words/s even at ElevenLabs speed 1.1, so 85
# words is ~37s; the voice step stretches up to 1.12x (or re-takes at speed 1.2) to land under 35s.
SPOKEN_MAX_WORDS = 85
SPOKEN_MIN_WORDS = 62   # ~24s of speech plus beat gaps: the 25s floor
SPOKEN_WPS = 2.35

# Tokens with digits that are names, not quantities.
LITERAL_TOKENS = ["401(k)", "401k", "1099s", "1099", "W-2s", "W-2"]
PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-z_0-9]+)\s*\}\}")
NUM_RE = re.compile(r"[-$]?\d[\d,]*(?:\.\d+)?\s?%?x?")


# --------------------------------------------------------------------------- numbers


def strip_literals(text: str) -> str:
    for tok in LITERAL_TOKENS:
        text = text.replace(tok, " ")
    return text


def raw_digits_outside_placeholders(text: str) -> list:
    """Digits the writer typed itself (forbidden: numbers must be placeholders)."""
    bare = PLACEHOLDER_RE.sub(" ", strip_literals(text))
    return re.findall(r"\S*\d\S*", bare)


def unknown_placeholders(text: str, facts: dict) -> list:
    return [k for k in PLACEHOLDER_RE.findall(text) if k not in facts]


def fill(text: str, facts: dict) -> str:
    return PLACEHOLDER_RE.sub(lambda m: facts[m.group(1)].display, text)


def _norm_num(s: str) -> str:
    return s.strip().rstrip(".,").replace(" ", "")


def numbers_verified(filled_text: str, facts: dict, extra_allowed=()) -> list:
    """Return numbers in final text that are not the display string of a fact."""
    allowed = {_norm_num(f.display).lstrip("-") for f in facts.values()} | {_norm_num(x) for x in extra_allowed}
    bad = []
    for m in NUM_RE.finditer(strip_literals(filled_text)):
        tok = _norm_num(m.group(0))
        if tok and tok not in allowed and tok.lstrip("-") not in allowed:
            bad.append(tok)
    return bad


# --------------------------------------------------------------------------- hooks


def classify_hook(text: str) -> str:
    """swipe.py's formula name; numeric hooks it cannot name fall back to a local family
    (prefixed "cm:") so the weekly audit still has something to learn per hook shape."""
    _, name = ig_swipe.classify(text, FORMULAS)
    if name and name != "unclassified":
        return name
    nums = re.findall(r"\$?\d[\d,.]*%?", text)
    t = text.lower()
    if re.search(r",? not \$?\d", t) or " vs" in t or " versus " in t:
        return "cm:number contrast"
    if text.rstrip().endswith("?"):
        return "cm:number question"
    if re.search(r"\b(cost|costs|lose|loses|lost|pay|pays)\b", t) and nums:
        return "cm:hidden cost"
    if re.search(r"\b(save|saves|keep|keeps|gain|ahead)\b", t) and nums:
        return "cm:hidden gain"
    if re.match(r"\s*\$?\d", text):
        return "cm:number lead"
    return "unclassified"


def score_hook(text: str) -> dict:
    results, overall, verdict, flags = ig_hookscore.run(text)
    return {
        "hook": text,
        "score": round(overall, 1),
        "verdict": verdict,
        "flags": flags,
        "checks": {k: round(v[0], 1) for k, v in results.items()},
        "formula": classify_hook(text),
        "passes": overall >= HOOK_MIN and not flags,
    }


# --------------------------------------------------------------------------- script


def humanize_script(text: str) -> tuple[str, dict]:
    clean, report = ig_humanize.humanize(text, LEX)
    return clean.strip(), report


def check_spoken(lines: list) -> dict:
    from src.render.speech import spoken_words
    per = [len(spoken_words(l)) for l in lines]
    total = sum(per)
    problems = []
    if total < SPOKEN_MIN_WORDS:
        problems.append(f"spoken length is {total} words with numbers read out (min {SPOKEN_MIN_WORDS}, about "
                        f"{SPOKEN_MIN_WORDS / SPOKEN_WPS:.0f}s): add a beat so the reel reaches 25s")
    if total > SPOKEN_MAX_WORDS:
        worst = sorted(range(len(per)), key=lambda i: -per[i])[:3]
        problems.append(
            f"spoken length is {total} words with numbers read out in full (max {SPOKEN_MAX_WORDS}, about "
            f"{SPOKEN_MAX_WORDS / SPOKEN_WPS:.0f}s): a figure like $3,305 is six spoken words. Say fewer numbers "
            f"aloud, since the spreadsheet already shows every cell. Longest beats: "
            + "; ".join(f'"{lines[i]}" ({per[i]} words)' for i in worst))
    return {"ok": not problems, "problems": problems, "spoken_words": total,
            "est_seconds": round(total / SPOKEN_WPS, 1), "per_beat_words": per,
            "per_beat_est_seconds": [round(n / SPOKEN_WPS, 1) for n in per]}


def check_beats(script: str) -> dict:
    a = ig_beats.analyse(script, wpm=WPM, target=30)
    problems = []
    if not a:
        return {"ok": False, "problems": ["empty script"], "analysis": None}
    rows = a["beats"]
    if rows[0]["dur"] > HOOK_MAX_S:
        problems.append(f"hook beat runs {rows[0]['dur']:.1f}s (max {HOOK_MAX_S:.0f}s): cut it to "
                        f"{int(HOOK_MAX_S * WPM / 60)} words or fewer")
    for r in rows:
        if r["dur"] > BEAT_MAX_S:
            problems.append(f"beat {r['n']} runs {r['dur']:.1f}s (max {BEAT_MAX_S:.0f}s): \"{r['text']}\"")
    if len(rows) != len([l for l in script.splitlines() if l.strip()]):
        problems.append("beats.py split a long line; keep one short sentence group per line")
    loops = any(n.startswith("Loops:") for n in a["notes"])
    if not loops:
        problems.append("no loop: the last beat must repeat a word from the hook")
    # The 25-35s total is judged on spoken length (check_spoken): beats.py counts "$3,305" as one
    # word, so its total undercounts what the voice says. Only its upper bound is kept here.
    total = a["total_seconds"]
    if total > LEN_MAX_S:
        problems.append(f"script is ~{total:.1f}s at {WPM} wpm; it must be {LEN_MIN_S:.0f}-{LEN_MAX_S:.0f}s "
                        f"({int(LEN_MIN_S * WPM / 60)}-{int(LEN_MAX_S * WPM / 60)} words)")
    return {"ok": not problems, "problems": problems, "analysis": a, "loop": loops,
            "total_seconds": total}


def check_detect(script: str) -> dict:
    results, overall, verdict = ig_detect.run(script, LEX)
    out = {"verdict": verdict, "human_score": round(overall, 1),
           "checks": {k: {"score": round(v[0], 1), "detail": v[1]} for k, v in results.items()}}
    out["ok"] = verdict == "PASS"
    if not out["ok"]:
        weakest = min(results, key=lambda k: results[k][0])
        out["problems"] = [f"detect.py verdict {verdict} ({overall:.1f}); weakest {weakest}: "
                           f"{results[weakest][1]}"]
    else:
        out["problems"] = []
    return out


# --------------------------------------------------------------------------- caption


def check_caption(text: str, keyword: str) -> dict:
    a = ig_caption.analyse(text)
    problems = []
    first_line = text.strip().split("\n")[0]
    if len(first_line) > CAPTION_FIRST_LINE:
        problems.append(f"caption first line is {len(first_line)} chars (max {CAPTION_FIRST_LINE})")
    if len(a["hashtags"]) > HASHTAG_MAX:
        problems.append(f"{len(a['hashtags'])} hashtags (max {HASHTAG_MAX})")
    if a["asks"] != ["comment a keyword"]:
        problems.append(f"caption asks must be exactly one keyword comment, found {a['asks'] or 'none'}")
    kw_hits = re.findall(r"\b[Cc]omment\s+([A-Z]{2,})\b", text)
    if kw_hits != [keyword]:
        problems.append(f"caption must name the keyword {keyword} once (found {kw_hits})")
    for c in a["checks"]:
        if c["status"] == "FAIL":
            problems.append(f"caption.py {c['check']}: {c['detail']}")
        elif c["status"] == "WARN":
            ad_only = (c["check"] == "TAG PLACEMENT" and
                       all(t.lower() == "#ad" for t in a["hashtags"]
                           if re.search(r"(?:^|\s)" + re.escape(t) + r"\b", a["visible"])))
            if not ad_only:
                problems.append(f"caption.py {c['check']} warning: {c['detail']}")
    return {"ok": not problems, "problems": problems, "verdict": a["verdict"], "analysis": a}


def to_json(obj) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False, default=str)
