"""
meta.py - a small client for Meta's official Instagram Graph API.

Two login flavours are supported (pick the one your app uses, see SETUP.md):
  IG_AUTH=facebook  (default)  Instagram API with Facebook Login -> graph.facebook.com
  IG_AUTH=instagram            Instagram API with Instagram Login -> graph.instagram.com

Environment: IG_USER_ID, IG_ACCESS_TOKEN, GRAPH_API_VERSION (default v24.0).
The access token is sent in the Authorization header and never logged.
"""

from __future__ import annotations

import os
import time

import requests

DEFAULT_VERSION = "v24.0"


class GraphError(RuntimeError):
    pass


class Graph:
    def __init__(self, token: str | None = None, ig_user_id: str | None = None, auth: str | None = None,
                 version: str | None = None, session=None):
        self.token = token or os.environ.get("IG_ACCESS_TOKEN", "")
        self.ig_user_id = ig_user_id or os.environ.get("IG_USER_ID", "")
        self.auth = (auth or os.environ.get("IG_AUTH", "facebook")).lower()
        self.version = version or os.environ.get("GRAPH_API_VERSION", DEFAULT_VERSION)
        host = "graph.instagram.com" if self.auth == "instagram" else "graph.facebook.com"
        self.base = f"https://{host}/{self.version}"
        self.http = session or requests.Session()
        if not self.token or not self.ig_user_id:
            raise GraphError("IG_ACCESS_TOKEN and IG_USER_ID must be set for live Graph API calls")

    def _req(self, method: str, path: str, params=None, data=None, retries=3):
        url = f"{self.base}/{path.lstrip('/')}"
        headers = {"Authorization": f"Bearer {self.token}"}
        for attempt in range(retries + 1):
            r = self.http.request(method, url, params=params, data=data, headers=headers, timeout=60)
            if r.status_code < 400:
                return r.json()
            try:
                err = r.json().get("error", {})
            except ValueError:
                err = {"message": r.text[:300]}
            transient = r.status_code >= 500 or err.get("is_transient") or err.get("code") in (1, 2, 4, 17, 32, 613)
            if transient and attempt < retries:
                time.sleep(5 * 2 ** attempt)
                continue
            raise GraphError(f"{method} {path} -> HTTP {r.status_code}: {err.get('message')} "
                             f"(code {err.get('code')}, subcode {err.get('error_subcode')}, "
                             f"trace {err.get('fbtrace_id')})")

    def get(self, path, **params):
        return self._req("GET", path, params=params)

    def post(self, path, **data):
        return self._req("POST", path, data=data)

    # ---- content publishing
    def publishing_limit(self) -> dict:
        d = self.get(f"{self.ig_user_id}/content_publishing_limit", fields="config,quota_usage")
        return (d.get("data") or [{}])[0]

    def create_reel_container(self, video_url: str, caption: str, share_to_feed: bool = True,
                              thumb_offset_ms: int | None = None) -> str:
        data = {"media_type": "REELS", "video_url": video_url, "caption": caption,
                "share_to_feed": "true" if share_to_feed else "false"}
        if thumb_offset_ms is not None:
            data["thumb_offset"] = str(int(thumb_offset_ms))
        return self.post(f"{self.ig_user_id}/media", **data)["id"]

    def wait_finished(self, container_id: str, timeout_s: int = 900, every_s: int = 10, log=print) -> dict:
        t0 = time.time()
        while True:
            d = self.get(container_id, fields="status_code,status")
            code = d.get("status_code")
            if code == "FINISHED":
                return d
            if code in ("ERROR", "EXPIRED"):
                raise GraphError(f"container {container_id} {code}: {d.get('status')}")
            if time.time() - t0 > timeout_s:
                raise GraphError(f"container {container_id} not FINISHED after {timeout_s}s (last {code})")
            log(f"[publish] container {code or 'pending'}; waiting {every_s}s")
            time.sleep(every_s)

    def publish(self, container_id: str) -> str:
        return self.post(f"{self.ig_user_id}/media_publish", creation_id=container_id)["id"]

    def media(self, media_id: str, fields="id,permalink,timestamp,media_product_type") -> dict:
        return self.get(media_id, fields=fields)

    # ---- insights
    def recent_media(self, limit: int = 100) -> list:
        out, after = [], None
        while len(out) < limit:
            params = {"fields": "id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count",
                      "limit": min(50, limit - len(out))}
            if after:
                params["after"] = after
            d = self.get(f"{self.ig_user_id}/media", **params)
            out += d.get("data", [])
            after = d.get("paging", {}).get("cursors", {}).get("after")
            if not after or not d.get("paging", {}).get("next"):
                break
        return out

    def media_insights(self, media_id: str, metrics: list) -> dict:
        """Ask for all metrics; if Meta rejects one (metrics get renamed/deprecated), drop it and retry."""
        metrics = list(metrics)
        while metrics:
            try:
                d = self.get(f"{media_id}/insights", metric=",".join(metrics))
                return {m["name"]: (m.get("values") or [{}])[0].get("value", m.get("total_value", {}).get("value"))
                        for m in d.get("data", [])}
            except GraphError as e:
                bad = next((m for m in metrics if m in str(e)), None)
                if not bad:
                    raise
                metrics.remove(bad)
        return {}
