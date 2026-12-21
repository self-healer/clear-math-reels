"""
publish.py - upload a finished reel to Cloudflare R2 and publish it with the Instagram Graph API.

    PUBLISH_MODE=dry_run  (default) nothing leaves the machine; the exact requests are logged
    PUBLISH_MODE=live     R2 upload -> POST /{IG_USER_ID}/media (REELS) -> poll FINISHED ->
                          POST /{IG_USER_ID}/media_publish -> permalink

    python -m src.publish out/2026-12-21_rent-vs-buy-400k/reel.mp4 --caption-file caption.txt --offer HOUSE

Live mode refuses to run while the offer it would promote still has REPLACE_ME links, when the
video fails ffprobe verification, or when the caption breaks Instagram's limits.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import mimetypes
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAPTION_MAX = 2200
HASHTAG_MAX_IG = 30


def publish_mode(cli_dry_run: bool = False) -> str:
    if cli_dry_run:
        return "dry_run"
    mode = os.environ.get("PUBLISH_MODE", "dry_run").strip().lower()
    if mode not in ("dry_run", "live"):
        raise SystemExit(f"PUBLISH_MODE must be dry_run or live, not {mode!r}")
    return mode


def offer_problems(offer_key: str) -> list:
    with open(os.path.join(ROOT, "config", "offers.json")) as fh:
        offer = json.load(fh)["offers"][offer_key]
    probs = []
    if "REPLACE_ME" in offer.get("url", ""):
        probs.append(f"offer {offer_key}: product url is still a placeholder")
    ref = offer.get("referral")
    if ref and ("REPLACE_ME" in ref.get("url", "") or "REPLACE_ME" in ref.get("name", "")):
        probs.append(f"offer {offer_key}: referral name/url is still a placeholder")
    return probs


def caption_problems(caption: str) -> list:
    probs = []
    if len(caption) > CAPTION_MAX:
        probs.append(f"caption is {len(caption)} chars (Instagram max {CAPTION_MAX})")
    if len(re.findall(r"#\w+", caption)) > HASHTAG_MAX_IG:
        probs.append("more than 30 hashtags")
    return probs


# --------------------------------------------------------------------------- R2

def r2_client():
    import boto3
    from botocore.config import Config
    acct = os.environ["R2_ACCOUNT_ID"]
    return boto3.client("s3", endpoint_url=f"https://{acct}.r2.cloudflarestorage.com",
                        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
                        aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
                        region_name="auto", config=Config(signature_version="s3v4", retries={"max_attempts": 5}))


def r2_key(path: str) -> str:
    run = os.path.basename(os.path.dirname(os.path.abspath(path)))
    return f"reels/{run}.mp4"


def upload_r2(path: str, key: str, log=print) -> str:
    """Upload and return an https URL Instagram's servers can fetch."""
    bucket = os.environ["R2_BUCKET"]
    s3 = r2_client()
    s3.upload_file(path, bucket, key, ExtraArgs={"ContentType": mimetypes.guess_type(path)[0] or "video/mp4",
                                                 "CacheControl": "public, max-age=86400"})
    base = os.environ.get("R2_PUBLIC_BASE_URL", "").rstrip("/")
    if base:
        url = f"{base}/{key}"
    else:      # private bucket: a presigned GET, valid long enough for Meta to fetch it
        url = s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": key}, ExpiresIn=6 * 3600)
    log(f"[publish] uploaded to r2://{bucket}/{key}")
    return url


# --------------------------------------------------------------------------- publish

def publish(video_path: str, caption: str, offer_key: str, mode: str, log=print, graph=None) -> dict:
    from src.render import verify
    rec = {"mode": mode, "video": os.path.relpath(video_path, ROOT), "at": dt.datetime.now(dt.timezone.utc).isoformat()}
    problems = []
    vr = verify.verify(video_path)
    if not vr["ok"]:
        problems.append("video failed verification: " + ", ".join(k for k, ok in vr["checks"].items() if not ok))
    problems += caption_problems(caption)
    key = r2_key(video_path)

    if mode == "dry_run":
        rec.update({
            "status": "dry_run",
            "would_upload": {"bucket": os.environ.get("R2_BUCKET", "<R2_BUCKET>"), "key": key},
            "would_request": [
                {"POST": "/{IG_USER_ID}/media", "media_type": "REELS", "video_url": f"<R2 url for {key}>",
                 "caption_chars": len(caption), "share_to_feed": True},
                {"GET": "/{container_id}?fields=status_code,status", "until": "FINISHED"},
                {"POST": "/{IG_USER_ID}/media_publish", "creation_id": "{container_id}"},
            ],
            "live_blockers": problems + offer_problems(offer_key),
        })
        log(f"[publish] dry run: nothing uploaded or posted ({len(rec['live_blockers'])} live blockers noted)")
        return rec

    problems += offer_problems(offer_key)
    if problems:
        raise SystemExit("refusing to publish live:\n  - " + "\n  - ".join(problems))

    from src.meta import Graph
    g = graph or Graph()
    try:
        lim = g.publishing_limit()
        log(f"[publish] publishing quota used: {lim.get('quota_usage')} of {lim.get('config', {}).get('quota_total')}")
    except Exception as e:                      # informational only
        log(f"[publish] could not read publishing limit ({e})")
    url = upload_r2(video_path, key, log)
    container = g.create_reel_container(url, caption, share_to_feed=True)
    log(f"[publish] container {container} created; polling")
    g.wait_finished(container, log=log)
    media_id = g.publish(container)
    info = g.media(media_id)
    rec.update({"status": "published", "r2_key": key, "container_id": container, "media_id": media_id,
                "permalink": info.get("permalink"), "timestamp": info.get("timestamp")})
    log(f"[publish] published {media_id} {info.get('permalink')}")
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--caption-file", required=True)
    ap.add_argument("--offer", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    with open(a.caption_file) as fh:
        caption = fh.read().strip()
    rec = publish(a.video, caption, a.offer, publish_mode(a.dry_run))
    print(json.dumps(rec, indent=2))


if __name__ == "__main__":
    sys.exit(main())
