"""
preflight.py - check that everything live posting needs is in place, without posting anything.

    python -m src.preflight            # all checks; exit 1 if any FAIL
    python -m src.preflight --offline  # config checks only (no network)

Checks, each PASS / WARN / FAIL with the fix:
  secrets    the env vars live mode needs are set (values are never printed)
  offers     no REPLACE_ME left in config/offers.json, and every link opens
  elevenlabs the key works, the voice is in your library, and the plan has characters left
  anthropic  the key works for ANTHROPIC_MODEL (optional: built-in scripts are used without it)
  meta       the token reads your Instagram account and its publishing quota (needs
             instagram_content_publish); with META_APP_ID/SECRET, the token's expiry and scopes
  r2         a small test file uploads, opens from the public internet without credentials
             (the way Instagram's servers fetch it), and is deleted again
  refresh    the monthly token refresh has what it needs (GH_PAT, app id/secret for Facebook Login)

Nothing is published, and the only thing written is the R2 test object, which is deleted.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "clear-math-reels-preflight/1.0"}

REQUIRED = ["ELEVENLABS_API_KEY", "IG_USER_ID", "IG_ACCESS_TOKEN",
            "R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET"]
# characters ElevenLabs bills per reel: the built-in scripts are 277-382 characters per take
# (numbers stay as digits), plus room for an occasional speed-1.2 retake
CHARS_PER_REEL = 450


class Report:
    def __init__(self):
        self.rows = []

    def add(self, area: str, status: str, msg: str):
        self.rows.append((area, status, msg))
        print(f"{status:4s}  {area:10s}  {msg}", flush=True)

    def ok(self, a, m): self.add(a, "PASS", m)
    def warn(self, a, m): self.add(a, "WARN", m)
    def fail(self, a, m): self.add(a, "FAIL", m)

    @property
    def failed(self):
        return [r for r in self.rows if r[1] == "FAIL"]

    def markdown(self) -> str:
        icon = {"PASS": "✅", "WARN": "⚠️", "FAIL": "❌"}
        out = ["| | Area | Result |", "|---|---|---|"]
        out += [f"| {icon[s]} | {a} | {m.replace('|', '/')} |" for a, s, m in self.rows]
        verdict = ("**Ready to go live.** Set the variable `PUBLISH_MODE=live`." if not self.failed else
                   f"**Not ready: {len(self.failed)} check(s) failed.** Fix them and run preflight again.")
        return "## Live-posting preflight\n\n" + verdict + "\n\n" + "\n".join(out) + "\n"


def env(name: str) -> str:
    return os.environ.get(name, "").strip()


def _http():
    import requests
    s = requests.Session()
    s.headers.update(UA)
    return s


# --------------------------------------------------------------------------- checks

def check_secrets(rep: Report):
    missing = [n for n in REQUIRED if not env(n)]
    if missing:
        rep.fail("secrets", "missing: " + ", ".join(missing) + " (SETUP.md section 3)")
    else:
        rep.ok("secrets", f"all {len(REQUIRED)} required secrets/variables are set")
    mode = env("PUBLISH_MODE") or "dry_run"
    if mode not in ("dry_run", "live"):
        rep.fail("secrets", f"PUBLISH_MODE is {mode!r}; use dry_run or live")
    else:
        rep.ok("secrets", f"PUBLISH_MODE is {mode}" + ("" if mode == "live" else
                                                      " (set it to live once everything passes)"))
    auth = (env("IG_AUTH") or "facebook").lower()
    if auth not in ("facebook", "instagram"):
        rep.fail("secrets", f"IG_AUTH is {auth!r}; use facebook or instagram")


def check_offers(rep: Report, online: bool):
    offers = json.load(open(os.path.join(ROOT, "config", "offers.json")))["offers"]
    links = []
    for key, o in offers.items():
        bad = []
        if "REPLACE_ME" in o.get("url", ""):
            bad.append("product url")
        ref = o.get("referral")
        if ref and ("REPLACE_ME" in ref.get("url", "") or "REPLACE_ME" in ref.get("name", "")):
            bad.append("referral name/url")
        if bad:
            rep.fail("offers", f"{key}: {' and '.join(bad)} still REPLACE_ME in config/offers.json")
        else:
            links.append((key, o["url"]))
            if ref:
                links.append((f"{key} referral", ref["url"]))
    if not online:
        return
    http = _http()
    for label, url in links:
        try:
            r = http.get(url, timeout=20, allow_redirects=True)
            if r.status_code < 400:
                rep.ok("offers", f"{label} link opens ({r.status_code})")
            else:
                rep.fail("offers", f"{label} link returns HTTP {r.status_code}: {url}")
        except Exception as e:
            rep.fail("offers", f"{label} link did not open: {type(e).__name__}")


def check_elevenlabs(rep: Report):
    key = env("ELEVENLABS_API_KEY")
    if not key:
        rep.fail("elevenlabs", "ELEVENLABS_API_KEY not set: live mode refuses the placeholder voice")
        return
    from src.render.speech import DEFAULT_VOICE_ID
    voice = env("ELEVENLABS_VOICE_ID") or DEFAULT_VOICE_ID
    http = _http()
    h = {"xi-api-key": key}
    r = http.get(f"https://api.elevenlabs.io/v1/voices/{voice}", headers=h, timeout=30)
    if r.status_code == 200:
        rep.ok("elevenlabs", f"voice '{r.json().get('name', voice)}' is available to this key")
    elif r.status_code in (401, 403):
        rep.fail("elevenlabs", f"key rejected (HTTP {r.status_code}); create a new key with Text to Speech access")
        return
    else:
        rep.fail("elevenlabs", f"voice {voice} not found (HTTP {r.status_code}): add it to My Voices "
                               "or set ELEVENLABS_VOICE_ID")
    r = http.get("https://api.elevenlabs.io/v1/user/subscription", headers=h, timeout=30)
    if r.status_code != 200:
        rep.warn("elevenlabs", f"could not read the plan (HTTP {r.status_code}); the key may lack "
                               "user_read permission. Check the character quota in the dashboard")
        return
    d = r.json()
    left = int(d.get("character_limit", 0)) - int(d.get("character_count", 0))
    reset = d.get("next_character_count_reset_unix")
    when = dt.datetime.fromtimestamp(reset, dt.timezone.utc).date().isoformat() if reset else "?"
    need = CHARS_PER_REEL * 31
    msg = f"{d.get('tier', '?')} plan: {left:,} characters left until {when}; a month of daily reels needs ~{need:,}"
    if left < CHARS_PER_REEL * 2:
        rep.fail("elevenlabs", msg)
    elif left < need:
        rep.warn("elevenlabs", msg + ". Upgrade the plan or runs will fail late in the month")
    else:
        rep.ok("elevenlabs", msg)


def check_anthropic(rep: Report):
    if not env("ANTHROPIC_API_KEY"):
        rep.warn("anthropic", "ANTHROPIC_API_KEY not set: every reel uses the checked built-in scripts "
                              "(30 topics, so they repeat after a month)")
        return
    import anthropic
    model = env("ANTHROPIC_MODEL") or "claude-opus-5-5"
    try:
        m = anthropic.Anthropic().models.retrieve(model)
        rep.ok("anthropic", f"key works; model {m.id} is available")
    except anthropic.AuthenticationError:
        rep.fail("anthropic", "ANTHROPIC_API_KEY was rejected")
    except anthropic.NotFoundError:
        rep.fail("anthropic", f"model {model} is not available to this key; unset ANTHROPIC_MODEL")
    except Exception as e:
        rep.warn("anthropic", f"could not check the key ({type(e).__name__})")


def check_meta(rep: Report):
    if not (env("IG_ACCESS_TOKEN") and env("IG_USER_ID")):
        rep.fail("meta", "IG_ACCESS_TOKEN and IG_USER_ID are needed (SETUP.md section 2)")
        return
    from src.meta import Graph, GraphError
    g = Graph()
    try:
        me = g.get(g.ig_user_id, fields="id,username")
        rep.ok("meta", f"token reads Instagram account @{me.get('username', '?')} ({g.auth} login)")
    except GraphError as e:
        rep.fail("meta", f"token cannot read IG_USER_ID: {e}")
        return
    try:
        lim = g.publishing_limit()
        total = (lim.get("config") or {}).get("quota_total", "?")
        rep.ok("meta", f"publishing allowed: {lim.get('quota_usage', 0)} of {total} posts used in the last 24h")
    except GraphError as e:
        rep.fail("meta", f"cannot read the publishing quota, so publishing would fail: {e}. The token needs "
                         "instagram_content_publish (Facebook Login) or instagram_business_content_publish")
    if g.auth == "facebook" and env("META_APP_ID") and env("META_APP_SECRET"):
        import requests
        r = requests.get(f"https://graph.facebook.com/{g.version}/debug_token", headers=UA, timeout=30,
                         params={"input_token": g.token,
                                 "access_token": f"{env('META_APP_ID')}|{env('META_APP_SECRET')}"})
        d = (r.json() or {}).get("data", {}) if r.ok else {}
        if not d:
            rep.warn("meta", f"could not inspect the token with the app id/secret (HTTP {r.status_code})")
        else:
            scopes = set(d.get("scopes") or [])
            need = {"instagram_basic", "instagram_content_publish", "instagram_manage_insights",
                    "pages_show_list", "pages_read_engagement"}
            if need - scopes:
                rep.fail("meta", "token is missing permissions: " + ", ".join(sorted(need - scopes)))
            else:
                rep.ok("meta", "token has publish and insights permissions")
            _expiry(rep, d.get("expires_at") or d.get("data_access_expires_at"))
    else:
        state = os.path.join(ROOT, "data", "token_state.json")
        if os.path.exists(state):
            exp = json.load(open(state)).get("expires_at")
            if exp:
                _expiry(rep, int(dt.datetime.fromisoformat(exp).timestamp()))


def _expiry(rep: Report, ts):
    if not ts:
        rep.ok("meta", "token does not expire")
        return
    days = (ts - time.time()) / 86400
    when = dt.datetime.fromtimestamp(ts, dt.timezone.utc).date().isoformat()
    if days < 0:
        rep.fail("meta", f"token expired on {when}")
    elif days < 10:
        rep.warn("meta", f"token expires {when} ({days:.0f} days); run refresh-token now")
    else:
        rep.ok("meta", f"token valid until {when} ({days:.0f} days)")


def check_r2(rep: Report):
    names = ["R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET"]
    if any(not env(n) for n in names):
        rep.fail("r2", "R2 credentials or bucket missing (SETUP.md section 1)")
        return
    from src.publish import r2_client
    s3 = r2_client()
    bucket = env("R2_BUCKET")
    key = f"preflight/{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%S}.txt"
    body = b"clear-math-reels preflight\n"
    try:
        s3.put_object(Bucket=bucket, Key=key, Body=body, ContentType="text/plain")
        rep.ok("r2", f"uploaded a test file to r2://{bucket}/{key}")
    except Exception as e:
        rep.fail("r2", f"upload failed: {type(e).__name__}: {str(e)[:200]}. Check the token has "
                       "Object Read & Write on this bucket")
        return
    try:
        base = env("R2_PUBLIC_BASE_URL").rstrip("/")
        if base:
            url, how = f"{base}/{key}", "public URL"
            if not base.startswith("https://"):
                rep.fail("r2", "R2_PUBLIC_BASE_URL must start with https://")
        else:
            url = s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": key}, ExpiresIn=600)
            how = "presigned URL"
        r = _http().get(url, timeout=30)
        if r.status_code == 200 and r.content == body:
            rep.ok("r2", f"the {how} opens without credentials, as Instagram will fetch it")
        else:
            rep.fail("r2", f"the {how} returned HTTP {r.status_code}; Instagram could not fetch the video")
    finally:
        try:
            s3.delete_object(Bucket=bucket, Key=key)
        except Exception:
            rep.warn("r2", f"could not delete the test file {key}")


def check_refresh(rep: Report):
    auth = (env("IG_AUTH") or "facebook").lower()
    missing = [] if env("GH_PAT") else ["GH_PAT"]
    if auth == "facebook":
        missing += [n for n in ("META_APP_ID", "META_APP_SECRET") if not env(n)]
    if missing:
        rep.warn("refresh", "monthly token refresh will not run without " + ", ".join(missing) +
                 "; the token then stops working after about 60 days")
    else:
        rep.ok("refresh", "monthly token refresh has what it needs")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="config checks only, no network")
    ap.add_argument("--summary", help="also write a markdown table to this file")
    a = ap.parse_args(argv)
    rep = Report()
    check_secrets(rep)
    check_offers(rep, online=not a.offline)
    if not a.offline:
        for fn in (check_elevenlabs, check_anthropic, check_meta, check_r2):
            try:
                fn(rep)
            except Exception as e:                       # a broken check is a failed check
                rep.fail(fn.__name__.replace("check_", ""), f"check crashed: {type(e).__name__}: {str(e)[:200]}")
    check_refresh(rep)
    if a.summary:
        with open(a.summary, "a") as fh:
            fh.write(rep.markdown())
    print("\nREADY to go live" if not rep.failed else f"\nNOT READY: {len(rep.failed)} failed")
    return 1 if rep.failed else 0


if __name__ == "__main__":
    sys.exit(main())
