"""
align.py - word timestamps for karaoke captions and number-synced cell pulses.

Primary: faster-whisper (`word_timestamps=True`) on the final voice track. The captions
always show the *script's* words (the exact, checked text), so whisper's words are only used
for timing: each beat's script words are matched to the whisper words inside that beat's
time span (difflib on normalized tokens), and unmatched words are interpolated.

Fallback (no faster-whisper, or the model cannot be downloaded): spread each beat's words
across its exact span, weighted by how long each word takes to say. Beat spans are exact
either way because every beat is synthesized separately.
"""

from __future__ import annotations

import difflib
import os
import re

from src.render.speech import spoken_form


def _norm(w: str) -> str:
    return re.sub(r"[^a-z0-9]", "", w.lower())


def _weight(word: str) -> float:
    spoken = spoken_form(word, "flite")
    return max(1.0, len(re.sub(r"[^A-Za-z0-9]", "", spoken)) / 4.0)


def proportional(beat_words, span):
    a, b = span
    ws = [_weight(w) for w in beat_words]
    total = sum(ws)
    out, t = [], a
    for w, k in zip(beat_words, ws):
        d = (b - a) * k / total
        out.append({"w": w, "start": round(t, 3), "end": round(t + d, 3)})
        t += d
    return out


def whisper_words(wav_path: str):
    """Returns [(word, start, end)] or None if faster-whisper is unavailable."""
    if os.environ.get("DISABLE_WHISPER"):
        return None
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return None
    try:
        model = WhisperModel(os.environ.get("WHISPER_MODEL", "base.en"), device="cpu", compute_type="int8")
        # decode with ffmpeg to 16 kHz mono float32 and pass the array: this skips PyAV, whose
        # newer releases reject an argument faster-whisper's own decoder passes
        import subprocess
        import numpy as np
        pcm = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", wav_path, "-ac", "1",
                              "-ar", "16000", "-f", "f32le", "-"], capture_output=True, check=True).stdout
        audio = np.frombuffer(pcm, dtype=np.float32)
        segments, _ = model.transcribe(audio, word_timestamps=True, language="en", vad_filter=False)
        return [(w.word.strip(), float(w.start), float(w.end)) for s in segments for w in (s.words or [])]
    except Exception as e:                       # model download blocked, etc.
        print(f"[align] faster-whisper unavailable ({e}); using proportional timing")
        return None


def align(beats: list, spans: list, wav_path: str):
    """Returns (per-beat word lists, method)."""
    ww = whisper_words(wav_path)
    out = []
    for b, span in zip(beats, spans):
        words = b["text"].split()
        base = proportional(words, span)
        if not ww:
            out.append(base)
            continue
        inside = [w for w in ww if w[1] >= span[0] - 0.15 and w[2] <= span[1] + 0.15]
        sm = difflib.SequenceMatcher(a=[_norm(w) for w in words],
                                     b=[_norm(spoken_form(w[0], "flite")) for w in inside], autojunk=False)
        timed = {}
        for blk in sm.get_matching_blocks():
            for k in range(blk.size):
                timed[blk.a + k] = inside[blk.b + k]
        # anchor matched words, interpolate the rest between anchors
        res = [dict(x) for x in base]
        anchors = sorted(timed)
        for i in anchors:
            res[i]["start"], res[i]["end"] = round(timed[i][1], 3), round(timed[i][2], 3)
        for i in range(len(res)):
            if i in timed:
                continue
            lo = max([j for j in anchors if j < i], default=None)
            hi = min([j for j in anchors if j > i], default=None)
            t0 = res[lo]["end"] if lo is not None else span[0]
            t1 = res[hi]["start"] if hi is not None else span[1]
            gaps = [j for j in range(len(res)) if (lo is None or j > lo) and (hi is None or j < hi)]
            k = gaps.index(i)
            step = max(t1 - t0, 0.01) / len(gaps)
            res[i]["start"], res[i]["end"] = round(t0 + k * step, 3), round(t0 + (k + 1) * step, 3)
        out.append(res)
    return out, ("faster-whisper" if ww else "proportional")
