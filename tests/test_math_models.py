"""Reference values checked against spreadsheet PMT/FV and standard amortization tables."""
import json
import re

import pytest

from src import math_models as mm


def test_pmt_reference_values():
    assert round(mm.pmt(320000, 0.065, 360), 2) == 2022.62     # =PMT(6.5%/12,360,-320000)
    assert round(mm.pmt(200000, 0.06, 360), 2) == 1199.10
    assert round(mm.pmt(100000, 0.0, 120), 2) == 833.33


def test_amortization_pays_to_zero_and_sums():
    rows = mm.amortize(320000, 0.065, 360)
    assert len(rows) == 360
    assert rows[-1]["balance"] < 0.01
    assert abs(sum(r["principal"] for r in rows) - 320000) < 0.01
    assert round(mm.total_interest(rows), 0) == round(2022.62 * 360 - 320000, 0) or \
        abs(mm.total_interest(rows) - (mm.pmt(320000, 0.065, 360) * 360 - 320000)) < 0.01


def test_fv_matches_loop():
    closed = mm.fv_monthly(300, 0.07, 480, 1000)
    bal = 1000.0
    for _ in range(480):
        bal = bal * (1 + 0.07 / 12) + 300
    assert abs(closed - bal) < 1e-6
    assert round(mm.fv_monthly(300, 0.07, 480)) == 787444      # =FV(7%/12,480,-300)


def test_se_tax():
    assert mm.se_tax(90000) == pytest.approx(12716.595)       # 90000*0.9235*0.153


def test_formatting():
    assert mm.money(3305.44) == "$3,305"
    assert mm.money(0.5) == "$1"                               # half-up, not banker's
    assert mm.money(74.345, cents=True) == "$74.35"
    assert mm.pct(0.065) == "6.5%" and mm.pct(0.0001) == "0.01%" and mm.pct(0.2) == "20%"
    assert mm.mult(2.0596) == "2.1x"


TOPICS = json.load(open("data/topics.json"))["topics"]


@pytest.mark.parametrize("topic", TOPICS, ids=[t["id"] for t in TOPICS])
def test_every_topic_is_consistent(topic):
    r = mm.run_topic(topic)
    keys = set(r.facts)
    for f in r.facts.values():
        assert f.display and "nan" not in f.display.lower() and "inf" not in f.display.lower()
        for ref in re.findall(r"\{([a-z_0-9]+)\}", f.formula):
            assert ref in keys, (f.key, ref)
    texts = [b["text"] for b in r.story] + r.hooks
    for text in texts:
        for ref in re.findall(r"\{\{([a-z_0-9]+)\}\}", text):
            assert ref in keys, ref
        assert not re.search(r"\d", re.sub(r"\{\{[a-z_0-9]+\}\}", "", text).replace("401(k)", "").replace("1099", "").replace("W-2", "")), text
    for b in r.story:
        assert b["scene"] in r.scenes
    for s in r.scenes.values():
        for k in s.get("rows", []) + s.get("items", []) + s.get("steps", []):
            assert k in keys
        for k in ("key", "sub_key", "start_key", "end_key", "target_key"):
            if s.get(k):
                assert s[k] in keys
    assert len(r.hooks) == 5


def test_specific_topic_numbers():
    by_id = {t["id"]: t for t in TOPICS}
    r = mm.run_topic(by_id["rent-vs-buy-400k"])
    assert r.facts["pi"].display == "$2,275" and r.facts["total"].display == "$3,305"
    r = mm.run_topic(by_id["mortgage-points-breakeven"])
    assert r.facts["be_months"].value == 61
    r = mm.run_topic(by_id["extra-principal-year1-vs-10"])
    assert r.facts["save_a"].value > r.facts["save_b"].value > 0
