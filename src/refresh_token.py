"""
refresh_token.py - monthly refresh of the long-lived Instagram access token.

  IG_AUTH=instagram  GET graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token
                     (the token must be at least 24h old and not yet expired; valid 60 days)
  IG_AUTH=facebook   GET graph.facebook.com/{v}/oauth/access_token?grant_type=fb_exchange_token
                     with META_APP_ID / META_APP_SECRET (a fresh 60-day user token).
                     If you publish with a Page token derived from a long-lived user token,
                     that Page token does not expire; refreshing is still harmless.

The new token is written to --out (mode 600) and never printed. The workflow stores it
back into the IG_ACCESS_TOKEN repository secret with `gh secret set`. Only the expiry date
goes into data/token_state.json.

    python -m src.refresh_token --out /tmp/new_token     (live)
    python -m src.refresh_token --dry-run                (shows the request shape only)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "data", "token_state.json")


def refresh(token: str, auth: str, version: str) -> dict:
    if auth == "instagram":
        r = requests.get("https://graph.instagram.com/refresh_access_token",
                         params={"grant_type": "ig_refresh_token", "access_token": token}, timeout=30)
    else:
        r = requests.get(f"https://graph.facebook.com/{version}/oauth/access_token",
                         params={"grant_type": "fb_exchange_token", "client_id": os.environ["META_APP_ID"],
                                 "client_secret": os.environ["META_APP_SECRET"], "fb_exchange_token": token},
                         timeout=30)
    if r.status_code >= 400:
        err = r.json().get("error", {}) if r.headers.get("content-type", "").startswith("application/json") else {}
        raise SystemExit(f"token refresh failed: HTTP {r.status_code} {err.get('message', '')} (code {err.get('code')})")
    return r.json()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", help="file to write the new token to")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    auth = os.environ.get("IG_AUTH", "facebook").lower()
    version = os.environ.get("GRAPH_API_VERSION", "v24.0")
    if a.dry_run:
        print(json.dumps({"auth": auth, "request": "GET graph.instagram.com/refresh_access_token (ig_refresh_token)"
                          if auth == "instagram" else f"GET graph.facebook.com/{version}/oauth/access_token "
                          "(fb_exchange_token)", "writes": "new token -> --out file; expiry -> data/token_state.json"},
                         indent=2))
        return
    token = os.environ.get("IG_ACCESS_TOKEN")
    if not token or not a.out:
        raise SystemExit("IG_ACCESS_TOKEN and --out are required")
    d = refresh(token, auth, version)
    new = d["access_token"]
    fd = os.open(a.out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(new)
    now = dt.datetime.now(dt.timezone.utc)
    exp = now + dt.timedelta(seconds=int(d.get("expires_in") or 60 * 86400))
    with open(STATE, "w") as fh:
        json.dump({"auth": auth, "refreshed_at": now.isoformat(timespec="seconds"),
                   "expires_at": exp.isoformat(timespec="seconds")}, fh, indent=2)
        fh.write("\n")
    print(f"[token] refreshed ({auth}); expires {exp.date()}; written to {a.out}")


if __name__ == "__main__":
    main()
