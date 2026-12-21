"""
verify.py - ffprobe/ffmpeg checks on a finished reel.

    python -m src.render.verify out/reel.mp4
"""

from __future__ import annotations

import json
import re
import subprocess
import sys


def probe(path: str) -> dict:
    p = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
                       capture_output=True, text=True, check=True)
    return json.loads(p.stdout)


def loudness(path: str) -> dict:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0",
                        "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    tail = p.stderr[p.stderr.rfind("Summary:"):]
    i = re.search(r"I:\s+(-?[\d.]+) LUFS", tail)
    tp = re.search(r"Peak:\s+(-?[\d.]+) dBFS", tail)
    return {"integrated_lufs": float(i.group(1)) if i else None, "true_peak_dbfs": float(tp.group(1)) if tp else None}


def faststart(path: str) -> bool:
    """moov atom must come before mdat."""
    with open(path, "rb") as fh:
        pos = 0
        order = []
        while len(order) < 8:
            fh.seek(pos)
            hdr = fh.read(16)
            if len(hdr) < 8:
                break
            size = int.from_bytes(hdr[:4], "big")
            kind = hdr[4:8].decode("latin-1")
            if size == 1:
                size = int.from_bytes(hdr[8:16], "big")
            order.append(kind)
            if size == 0:
                break
            pos += size
    return "moov" in order and "mdat" in order and order.index("moov") < order.index("mdat")


def verify(path: str, min_s=25.0, max_s=35.0) -> dict:
    info = probe(path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dur = float(info["format"]["duration"])
    num, den = (int(x) for x in v["r_frame_rate"].split("/"))
    fps = num / den
    loud = loudness(path) if a else {}
    checks = {
        "resolution_1080x1920": (v["width"], v["height"]) == (1080, 1920),
        "codec_h264": v["codec_name"] == "h264",
        "pix_fmt_yuv420p": v.get("pix_fmt") == "yuv420p",
        "fps_30": abs(fps - 30) < 0.01,
        "audio_aac": bool(a) and a["codec_name"] == "aac",
        "audio_48k": bool(a) and a.get("sample_rate") == "48000",
        f"duration_{min_s:.0f}_{max_s:.0f}s": min_s <= dur <= max_s,
        "faststart_moov_first": faststart(path),
        "loudness_-14_LUFS_±1": loud.get("integrated_lufs") is not None and abs(loud["integrated_lufs"] + 14) <= 1.0,
        "true_peak_<=-1dBFS": loud.get("true_peak_dbfs") is not None and loud["true_peak_dbfs"] <= -1.0,
    }
    return {"ok": all(checks.values()), "checks": checks,
            "facts": {"width": v["width"], "height": v["height"], "codec": v["codec_name"], "profile": v.get("profile"),
                      "pix_fmt": v.get("pix_fmt"), "fps": round(fps, 3), "duration_s": round(dur, 3),
                      "audio_codec": a and a["codec_name"], "audio_rate": a and a.get("sample_rate"),
                      "size_mb": round(int(info["format"]["size"]) / 1e6, 2), **loud}}


if __name__ == "__main__":
    r = verify(sys.argv[1])
    print(json.dumps(r, indent=2))
    sys.exit(0 if r["ok"] else 1)
