import json

import pytest

from src import preflight as pf


class FakeResp:
    def __init__(self, status=200, data=None, content=b""):
        self.status_code, self._data, self.content = status, data or {}, content
        self.ok = status < 400

    def json(self):
        return self._data


def statuses(rep, area):
    return [s for a, s, _ in rep.rows if a == area]


def test_missing_secrets_fail_without_printing_values(monkeypatch, capsys):
    for n in pf.REQUIRED:
        monkeypatch.delenv(n, raising=False)
    monkeypatch.setenv("IG_ACCESS_TOKEN", "SECRET-TOKEN-VALUE")
    rep = pf.Report()
    pf.check_secrets(rep)
    assert "FAIL" in statuses(rep, "secrets")
    out = capsys.readouterr().out
    assert "SECRET-TOKEN-VALUE" not in out and "IG_ACCESS_TOKEN" not in out.split("missing:")[1]


def test_placeholder_offers_fail():
    rep = pf.Report()
    pf.check_offers(rep, online=False)
    assert statuses(rep, "offers") and set(statuses(rep, "offers")) == {"FAIL"}


def test_offer_links_checked(monkeypatch, tmp_path):
    offers = {"offers": {"SHEET": {"url": "https://shop.example/a", "referral": None},
                         "TAX": {"url": "https://shop.example/b",
                                 "referral": {"name": "Tool", "url": "https://ref.example/x"}}}}
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "offers.json").write_text(json.dumps(offers))
    monkeypatch.setattr(pf, "ROOT", str(tmp_path))

    class Http:
        def get(self, url, **kw):
            return FakeResp(404 if "ref.example" in url else 200)
    monkeypatch.setattr(pf, "_http", lambda: Http())
    rep = pf.Report()
    pf.check_offers(rep, online=True)
    assert statuses(rep, "offers") == ["PASS", "PASS", "FAIL"]


def test_meta_reads_account_and_quota(monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN", "t")
    monkeypatch.setenv("IG_USER_ID", "178")
    monkeypatch.setenv("IG_AUTH", "instagram")
    from src import meta

    def fake_req(self, method, path, params=None, data=None, retries=3):
        if path.endswith("content_publishing_limit"):
            return {"data": [{"quota_usage": 1, "config": {"quota_total": 100}}]}
        return {"id": "178", "username": "clearmath"}
    monkeypatch.setattr(meta.Graph, "_req", fake_req)
    rep = pf.Report()
    pf.check_meta(rep)
    assert statuses(rep, "meta")[:2] == ["PASS", "PASS"]
    assert "@clearmath" in rep.rows[0][2]


def test_meta_without_publish_permission_fails(monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN", "t")
    monkeypatch.setenv("IG_USER_ID", "178")
    monkeypatch.setenv("IG_AUTH", "instagram")
    from src import meta

    def fake_req(self, method, path, params=None, data=None, retries=3):
        if path.endswith("content_publishing_limit"):
            raise meta.GraphError("HTTP 403: missing permission (code 10)")
        return {"id": "178", "username": "clearmath"}
    monkeypatch.setattr(meta.Graph, "_req", fake_req)
    rep = pf.Report()
    pf.check_meta(rep)
    assert "FAIL" in statuses(rep, "meta")


@pytest.mark.parametrize("fetch_status,expected", [(200, "PASS"), (403, "FAIL")])
def test_r2_upload_public_fetch_and_cleanup(monkeypatch, fetch_status, expected):
    for n, v in {"R2_ACCOUNT_ID": "a", "R2_ACCESS_KEY_ID": "k", "R2_SECRET_ACCESS_KEY": "s",
                 "R2_BUCKET": "reels", "R2_PUBLIC_BASE_URL": "https://media.example"}.items():
        monkeypatch.setenv(n, v)
    calls = []

    class S3:
        def put_object(self, **kw):
            calls.append(("put", kw["Key"]))
            self.body = kw["Body"]

        def delete_object(self, **kw):
            calls.append(("delete", kw["Key"]))
    s3 = S3()
    import src.publish
    monkeypatch.setattr(src.publish, "r2_client", lambda: s3)

    class Http:
        def get(self, url, **kw):
            assert url.startswith("https://media.example/preflight/")
            return FakeResp(fetch_status, content=s3.body if fetch_status == 200 else b"")
    monkeypatch.setattr(pf, "_http", lambda: Http())
    rep = pf.Report()
    pf.check_r2(rep)
    assert statuses(rep, "r2")[-1] == expected
    assert [c[0] for c in calls] == ["put", "delete"]


def test_elevenlabs_quota(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "x")

    class Http:
        def get(self, url, **kw):
            if url.endswith("/subscription"):
                return FakeResp(200, {"tier": "starter", "character_limit": 30000, "character_count": 29000,
                                      "next_character_count_reset_unix": 1800000000})
            return FakeResp(200, {"name": "Valerius"})
    monkeypatch.setattr(pf, "_http", lambda: Http())
    rep = pf.Report()
    pf.check_elevenlabs(rep)
    assert statuses(rep, "elevenlabs") == ["PASS", "FAIL"]      # 1,000 characters left is under 2 reels


def test_markdown_verdict():
    rep = pf.Report()
    rep.ok("x", "fine")
    assert "Ready to go live" in rep.markdown()
    rep.fail("y", "a|b")
    md = rep.markdown()
    assert "Not ready: 1" in md and "a/b" in md
