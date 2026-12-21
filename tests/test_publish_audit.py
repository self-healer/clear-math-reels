import datetime as dt
import json
import os

import pytest

from src import audit, pipeline, publish
from src.meta import Graph, GraphError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Resp:
    def __init__(self, code, body):
        self.status_code, self._body, self.text = code, body, json.dumps(body)

    def json(self):
        return self._body


class FakeSession:
    """Scripted Graph API: records every call, answers from a queue of (method, path-suffix, response)."""
    def __init__(self, script):
        self.script, self.calls = list(script), []

    def request(self, method, url, params=None, data=None, headers=None, timeout=None):
        self.calls.append((method, url, params, data, headers))
        exp_method, suffix, resp = self.script.pop(0)
        assert method == exp_method and url.endswith(suffix), (method, url, exp_method, suffix)
        return resp


def graph(script):
    return Graph(token="T", ig_user_id="17841", auth="facebook", version="v24.0", session=FakeSession(script))


def test_live_publish_flow(monkeypatch, tmp_path):
    g = graph([
        ("GET", "/17841/content_publishing_limit", Resp(200, {"data": [{"quota_usage": 1, "config": {"quota_total": 100}}]})),
        ("POST", "/17841/media", Resp(200, {"id": "C1"})),
        ("GET", "/C1", Resp(200, {"status_code": "IN_PROGRESS"})),
        ("GET", "/C1", Resp(200, {"status_code": "FINISHED"})),
        ("POST", "/17841/media_publish", Resp(200, {"id": "M1"})),
        ("GET", "/M1", Resp(200, {"id": "M1", "permalink": "https://www.instagram.com/reel/x/"})),
    ])
    monkeypatch.setattr("src.render.verify.verify", lambda p: {"ok": True, "checks": {}})
    monkeypatch.setattr(publish, "offer_problems", lambda k: [])
    monkeypatch.setattr(publish, "upload_r2", lambda p, k, log=print: "https://cdn.example/reels/x.mp4")
    monkeypatch.setattr("time.sleep", lambda s: None)
    video = tmp_path / "run" / "reel.mp4"
    video.parent.mkdir()
    video.write_bytes(b"x")
    rec = publish.publish(str(video), "caption #ad", "TAX", "live", log=lambda m: None, graph=g)
    assert rec["status"] == "published" and rec["media_id"] == "M1" and rec["container_id"] == "C1"
    create = g.http.calls[1]
    assert create[3]["media_type"] == "REELS" and create[3]["video_url"].startswith("https://")
    assert create[4]["Authorization"] == "Bearer T" and "access_token" not in (create[3] or {})


def test_container_error_raises(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    g = graph([("GET", "/C9", Resp(200, {"status_code": "ERROR", "status": "Error: video too short"}))])
    with pytest.raises(GraphError, match="ERROR"):
        g.wait_finished("C9", log=lambda m: None)


def test_live_refuses_placeholder_offers(monkeypatch, tmp_path):
    monkeypatch.setattr("src.render.verify.verify", lambda p: {"ok": True, "checks": {}})
    v = tmp_path / "r" / "reel.mp4"
    v.parent.mkdir()
    v.write_bytes(b"x")
    assert publish.offer_problems("TAX")            # the shipped config still has REPLACE_ME links
    with pytest.raises(SystemExit, match="refusing"):
        publish.publish(str(v), "c", "TAX", "live", log=lambda m: None)


def test_dry_run_makes_no_calls(monkeypatch, tmp_path):
    monkeypatch.setattr("src.render.verify.verify", lambda p: {"ok": True, "checks": {}})
    monkeypatch.setattr(publish, "upload_r2", lambda *a, **k: pytest.fail("dry run uploaded"))
    v = tmp_path / "r" / "reel.mp4"
    v.parent.mkdir()
    v.write_bytes(b"x")
    rec = publish.publish(str(v), "c", "HOUSE", "dry_run", log=lambda m: None)
    assert rec["status"] == "dry_run" and rec["would_request"][0]["media_type"] == "REELS"


def test_publish_mode(monkeypatch):
    monkeypatch.delenv("PUBLISH_MODE", raising=False)
    assert publish.publish_mode() == "dry_run"
    monkeypatch.setenv("PUBLISH_MODE", "live")
    assert publish.publish_mode() == "live" and publish.publish_mode(cli_dry_run=True) == "dry_run"
    monkeypatch.setenv("PUBLISH_MODE", "yolo")
    with pytest.raises(SystemExit):
        publish.publish_mode()


def test_audit_ranking_and_memory():
    fx = json.load(open(os.path.join(ROOT, "tests", "fixtures", "insights_sample.json")))
    ranked = audit.rank(fx["insights"], fx["history"])
    assert ranked[0]["topic_id"] == "start-25-vs-35"
    assert ranked == sorted(ranked, key=lambda r: -r["rank"])
    med = sorted(r["views"] for r in fx["insights"])
    mem = audit.build_memory(ranked, (med[3] + med[4]) / 2)
    assert all(-8 <= w <= 8 for w in mem["hook_formula_weights"].values())
    assert mem["top_hooks"][0]["outlier_multiple"] >= mem["top_hooks"][-1]["outlier_multiple"] >= 1.0
    assert set(mem) >= {"top_hooks", "hook_formula_weights", "weak_formulas", "topic_weights", "model_weights"}


def test_pick_topic_avoids_recent_and_is_deterministic():
    topics = json.load(open(os.path.join(ROOT, "data", "topics.json")))["topics"]
    history = [{"topic_id": t["id"]} for t in topics[:20]]
    day = dt.date(2027, 1, 5)
    a = pipeline.pick_topic(topics, history, {}, day)
    assert a["id"] not in {h["topic_id"] for h in history}
    assert pipeline.pick_topic(topics, history, {}, day)["id"] == a["id"]
    # everything ran recently: falls back to the least recently used
    full = [{"topic_id": t["id"]} for t in topics] * 2
    assert pipeline.pick_topic(topics, full, {}, day)["id"] in {t["id"] for t in topics[:5]}
