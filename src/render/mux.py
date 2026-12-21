"""
mux.py - final audio mix and mux.

  voice  : loudness-normalized, the program level
  bed    : lo-fi bed, normalized to -24 LUFS on its own (a -24 dB bed under the voice),
           then mixed under the voice
  master : two-pass EBU R128 loudnorm to -14 LUFS integrated, -1.5 dBTP, LRA 11
  video  : H.264 High, yuv420p, 30 fps, 1080x1920; AAC-LC 48 kHz 192 kb/s; +faststart
"""

from __future__ import annotations

import json
import re
import subprocess

TARGET_I = -14.0
TARGET_TP = -1.5
TARGET_LRA = 11.0
BED_LUFS = -24.0


def _ff(args, capture=False):
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-y", *args],
                       capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-2000:])
    return p.stderr


def _loudnorm_measure(path: str, I: float, TP: float, LRA: float) -> dict:
    err = _ff(["-i", path, "-af", f"loudnorm=I={I}:TP={TP}:LRA={LRA}:print_format=json", "-f", "null", "-"])
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", err, re.S)
    return json.loads(m.group(0))


def loudnorm(src: str, dst: str, I: float, TP: float, LRA: float):
    """Two-pass loudnorm (linear where possible) to a 48 kHz WAV."""
    m = _loudnorm_measure(src, I, TP, LRA)
    af = (f"loudnorm=I={I}:TP={TP}:LRA={LRA}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:"
          f"linear=true:print_format=summary")
    _ff(["-i", src, "-af", af, "-ar", "48000", dst])
    return m


def mix(voice_wav: str, bed_wav: str, out_wav: str, duration: float, work: str):
    v = f"{work}/voice_norm.wav"
    bd = f"{work}/bed_norm.wav"
    loudnorm(voice_wav, v, TARGET_I, TARGET_TP, TARGET_LRA)
    loudnorm(bed_wav, bd, BED_LUFS, -6.0, 11.0)
    # pad the voice to the video length, mix (no amix auto-attenuation), then master
    pre = f"{work}/premix.wav"
    _ff(["-i", v, "-i", bd, "-filter_complex",
         f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,apad=whole_dur={duration}[v];"
         f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=0:{duration}[b];"
         f"[v][b]amix=inputs=2:duration=first:normalize=0[m]",
         "-map", "[m]", "-t", f"{duration}", pre])
    loudnorm(pre, out_wav, TARGET_I, TARGET_TP, TARGET_LRA)


def mux(video_mp4: str, audio_wav: str, out_mp4: str, duration: float):
    _ff(["-i", video_mp4, "-i", audio_wav, "-map", "0:v:0", "-map", "1:a:0",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
         "-t", f"{duration}", "-movflags", "+faststart", "-metadata", "comment=Clear Math - educational math",
         out_mp4])
