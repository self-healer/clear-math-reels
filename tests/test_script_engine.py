import json

import pytest

from src import gates, script_engine as se
from src.math_models import run_topic

TOPICS = se.load_json("data/topics.json")["topics"]
OFFERS = se.load_json("config/offers.json")


@pytest.mark.parametrize("topic", TOPICS, ids=[t["id"] for t in TOPICS])
def test_builtin_script_passes_every_gate(topic):
    pkg, result = se.generate(topic, source="builtin", log=lambda m: None)
    g = pkg.gates
    assert g["hook"]["score"] >= 75 and not g["hook"]["flags"]
    rows = g["beats"]["beats"]
    assert rows[0]["dur"] <= 3.0 and all(r["dur"] <= 4.0 for r in rows)
    assert g["beats"]["loop"] and g["beats"]["total_seconds"] <= 35
    # length is judged on what the voice says, numbers read out in full
    sp = g["spoken"]
    assert sp["ok"] and gates.SPOKEN_MIN_WORDS <= sp["spoken_words"] <= gates.SPOKEN_MAX_WORDS
    assert g["detect"]["verdict"] == "PASS"
    assert not g["humanize"]["structures"]
    assert g["caption"]["ok"] and g["caption"]["first_line_chars"] <= 125
    assert len(pkg.caption.split("\n")[0]) <= 125
    assert pkg.caption.count("#") <= 5
    assert g["numbers"]["ok"]
    # every number spoken is a calculated fact
    assert gates.numbers_verified(pkg.script_text, result.facts) == []


def test_typed_digits_are_rejected():
    t = TOPICS[0]
    r = run_topic(t)
    d = se.builtin_draft(t, r)
    d.beats[2] = dict(d.beats[2], text="Your lender quotes $2,000 a month.")
    ev = se.evaluate(d, t, r, OFFERS, {})
    assert not ev["ok"] and any("typed number" in p for p in ev["problems"])


def test_unknown_placeholder_rejected():
    t = TOPICS[0]
    r = run_topic(t)
    d = se.builtin_draft(t, r)
    d.hooks[0] = "Your house costs {{made_up}} a month."
    ev = se.evaluate(d, t, r, OFFERS, {})
    assert not ev["ok"] and any("unknown placeholder" in p for p in ev["problems"])


class FakeWriter:
    """Stands in for ClaudeWriter: a bad first draft, then a good rewrite."""
    calls = []

    def __init__(self):
        pass

    def draft(self, topic, result, offers, memory):
        FakeWriter.calls.append("draft")
        d = se.builtin_draft(topic, result)
        d.source = "llm"
        d.beats[1] = dict(d.beats[1], text="It costs 2000 dollars.")   # typed number -> must fail
        return d

    def rewrite(self, problems):
        FakeWriter.calls.append(("rewrite", problems))
        t = TOPICS[0]
        d = se.builtin_draft(t, run_topic(t))
        d.source = "llm"
        return d


def test_llm_rewrite_loop(monkeypatch):
    FakeWriter.calls = []
    monkeypatch.setattr(se, "ClaudeWriter", FakeWriter)
    pkg, _ = se.generate(TOPICS[0], source="llm", log=lambda m: None)
    assert pkg.source == "llm" and pkg.attempts == 2
    assert FakeWriter.calls[0] == "draft"
    assert any("typed number" in p for p in FakeWriter.calls[1][1])


def test_llm_failure_falls_back_to_builtin(monkeypatch):
    class Broken:
        def __init__(self):
            raise RuntimeError("no network")
    monkeypatch.setattr(se, "ClaudeWriter", Broken)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    pkg, _ = se.generate(TOPICS[0], source="auto", log=lambda m: None)
    assert pkg.source == "builtin"
    assert "LLM unavailable" in pkg.feedback_history[0]["problems"][0]
