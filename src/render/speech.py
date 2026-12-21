"""
speech.py - voiceover per beat.

  ElevenLabs (ELEVENLABS_API_KEY set and not --dry-run): one request per beat, with the
  neighbouring beats passed as previous_text / next_text so prosody stays continuous.
  flite (--dry-run, or no key): ffmpeg's built-in flite voice. Robotic, offline, free;
  it exists so the whole pipeline can run end to end without credentials.

Beats are synthesized separately so beat boundaries are exact; the visual timeline uses
them. Output: one 48 kHz mono WAV plus the start/end of every beat.
"""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import wave

import numpy as np

SR = 48000
GAP_S = 0.14          # pause between beats
# "Valerius - Warm, Calm & Clear Narrator" (ElevenLabs voice library): deep, steady, unhurried,
# made for educational explainers. Add it to "My Voices" once in ElevenLabs; override with
# ELEVENLABS_VOICE_ID.
DEFAULT_VOICE_ID = "n2I64xSonfKNx53MHhcF"
LEAD_S = 0.12         # silence before the first word


def spoken_form(text: str, engine: str) -> str:
    """Rewrite on-screen tokens into what the voice should say."""
    t = text.replace("401(k)", "four oh one K").replace("W-2", "W two")
    t = re.sub(r"\b1099s?\b", "ten ninety-nine", t)
    t = re.sub(r"(\d)(?:\.0)?x\b", r"\1 times", t)                    # 2.1x -> 2.1 times
    t = re.sub(r"(\d+)-(year|month|week)", r"\1 \2", t)
    if engine == "flite":
        def money(m):
            whole, cents = m.group(1).replace(",", ""), m.group(2)
            s = f"{whole} dollars"
            if cents and int(cents):
                s += f" and {int(cents)} cents"
            return s
        t = re.sub(r"-?\$(\d[\d,]*)(?:\.(\d\d))?", money, t)
        t = re.sub(r"(\d[\d,]*(?:\.\d+)?)%", lambda m: m.group(1).replace(",", "") + " percent", t)
        t = re.sub(r"(\d),(\d{3})", r"\1\2", t)
        t = t.replace("'", "")                     # flite's text filter dislikes quotes
    return t


_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
         "sixteen seventeen eighteen nineteen").split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def number_words(n: int) -> list:
    """English words for a whole number, the way a narrator reads it ("twenty-one" = 1 word)."""
    if n < 20:
        return [_ONES[n]]
    if n < 100:
        return [_TENS[n // 10] + ("-" + _ONES[n % 10] if n % 10 else "")]
    if n < 1000:
        return [_ONES[n // 100], "hundred"] + (number_words(n % 100) if n % 100 else [])
    for d, name in ((10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")):
        if n >= d:
            return number_words(n // d) + [name] + (number_words(n % d) if n % d else [])
    return []


def spoken_words(text: str) -> list:
    """The words the voice actually says, numbers read out in full
    ("$3,305" -> three thousand three hundred five dollars)."""
    t = spoken_form(text, "elevenlabs")
    out = []
    for tok in re.findall(r"-?\$?\d[\d,]*(?:\.\d+)?%?|[A-Za-z][A-Za-z'-]*", t):
        m = re.fullmatch(r"(-?)(\$?)(\d[\d,]*)(?:\.(\d+))?(%?)", tok)
        if not m:
            out.append(tok)
            continue
        neg, dollar, whole, frac, pct = m.groups()
        w = (["minus"] if neg else []) + number_words(int(whole.replace(",", "")))
        if frac and dollar:                      # $36.06 -> thirty-six dollars and six cents
            w += ["dollars", "and"] + number_words(int(frac)) + ["cents"]
        else:
            if frac:                             # 6.5 -> six point five
                w += ["point"] + [_ONES[int(c)] for c in frac]
            if dollar:
                w.append("dollars")
        if pct:
            w.append("percent")
        out += w
    return out


def _read_wav(data: bytes) -> np.ndarray:
    with wave.open(io.BytesIO(data)) as w:
        raw = w.readframes(w.getnframes())
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if w.getnchannels() == 2:
            x = x.reshape(-1, 2).mean(axis=1)
        assert w.getframerate() == SR, w.getframerate()
    return x


def _to_wav48k(src_bytes: bytes, fmt: str) -> np.ndarray:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", fmt, "-i", "pipe:0",
                        "-ac", "1", "-ar", str(SR), "-f", "wav", "pipe:1"],
                       input=src_bytes, capture_output=True, check=True)
    return _read_wav(p.stdout)


def _trim(x: np.ndarray, thresh=0.006) -> np.ndarray:
    idx = np.where(np.abs(x) > thresh)[0]
    if not len(idx):
        return x
    a = max(idx[0] - int(0.02 * SR), 0)
    b = min(idx[-1] + int(0.06 * SR), len(x))
    return x[a:b]


def flite_beat(text: str) -> np.ndarray:
    safe = spoken_form(text, "flite").replace(":", " ").replace("\\", " ")
    p = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                        "-i", f"flite=text='{safe}':voice=slt", "-ac", "1", "-ar", str(SR),
                        "-f", "wav", "pipe:1"], capture_output=True, check=True)
    return _trim(_read_wav(p.stdout))


def elevenlabs_beat(text: str, prev_text: str, next_text: str, speed: float = 1.0) -> np.ndarray:
    import requests
    voice = os.environ.get("ELEVENLABS_VOICE_ID", "").strip() or DEFAULT_VOICE_ID
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"], "accept": "audio/mpeg"},
        json={k: v for k, v in {
            "text": spoken_form(text, "elevenlabs"),
            "model_id": os.environ.get("ELEVENLABS_MODEL_ID", "").strip() or "eleven_multilingual_v2",
            "previous_text": spoken_form(prev_text, "elevenlabs") if prev_text else None,
            "next_text": spoken_form(next_text, "elevenlabs") if next_text else None,
            "voice_settings": {"stability": 0.55, "similarity_boost": 0.8, "style": 0.15,
                               "use_speaker_boost": True, "speed": speed},
        }.items() if v is not None},
        timeout=120,
    )
    if r.status_code != 200:
        raise RuntimeError(f"ElevenLabs {r.status_code}: {r.text[:300]}")
    return _trim(_to_wav48k(r.content, "mp3"))


def synthesize(beats: list, engine: str, speed: float = 1.0):
    """Returns (audio float32 mono 48k, [(start, end)] per beat)."""
    clips = []
    for i, b in enumerate(beats):
        if engine == "elevenlabs":
            prev_t = beats[i - 1]["text"] if i else ""
            next_t = beats[i + 1]["text"] if i + 1 < len(beats) else ""
            clips.append(elevenlabs_beat(b["text"], prev_t, next_t, speed))
        else:
            clips.append(flite_beat(b["text"]))
    out, spans, t = [np.zeros(int(LEAD_S * SR), np.float32)], [], LEAD_S
    for c in clips:
        spans.append((t, t + len(c) / SR))
        out.append(c.astype(np.float32))
        out.append(np.zeros(int(GAP_S * SR), np.float32))
        t += len(c) / SR + GAP_S
    return np.concatenate(out), spans


def write_wav(path: str, x: np.ndarray, sr: int = SR):
    y = np.clip(x, -1, 1)
    y = (y * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1 if y.ndim == 1 else y.shape[1])
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(y.tobytes())


def atempo(in_wav: str, out_wav: str, factor: float):
    chain = []
    f = factor
    while f > 2.0:
        chain.append("atempo=2.0")
        f /= 2.0
    chain.append(f"atempo={f:.5f}")
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", in_wav,
                    "-af", ",".join(chain), "-ar", str(SR), out_wav], check=True)


def default_speed() -> float:
    """ElevenLabs narration speed (0.7-1.2). Valerius reads about 137 wpm at 1.0; 1.1 sounds
    natural for a short explainer and gives about 150 wpm."""
    try:
        return min(1.2, max(0.7, float(os.environ.get("ELEVENLABS_SPEED", "1.1"))))
    except ValueError:
        return 1.1


def build_voice(beats: list, out_wav: str, engine: str, min_s=25.0, max_s=35.0, log=print):
    """Synthesize, then fit total length into [min_s, max_s - tail].

    ElevenLabs takes vary in length by several percent, so the order is: one take at the
    default speed; a gentle time-stretch (at most 1.12x) if it runs long; only if that is not
    enough, one more take at speed 1.2, keeping whichever take is shorter. flite, the dry-run
    placeholder voice, may be stretched up to 1.8x.
    """
    tail = 0.6
    target_max = max_s - tail - 0.2
    cap = 1.12 if engine == "elevenlabs" else 1.8
    speed = default_speed() if engine == "elevenlabs" else 1.0
    audio, spans = synthesize(beats, engine, speed=speed)
    dur = len(audio) / SR
    if engine == "elevenlabs":
        log(f"[voice] ElevenLabs take at speed {speed:.2f}: {dur:.1f}s")
        if dur / target_max > cap and speed < 1.2:
            a2, s2 = synthesize(beats, engine, speed=1.2)
            d2 = len(a2) / SR
            log(f"[voice] retake at speed 1.20: {d2:.1f}s")
            if d2 < dur:
                audio, spans, dur = a2, s2, d2
    factor = 1.0
    tmp = out_wav + ".raw.wav"
    write_wav(tmp, audio)
    if dur > target_max:
        factor = dur / target_max
        if factor > cap:
            os.remove(tmp)
            raise RuntimeError(f"voiceover is {dur:.1f}s; fitting {max_s:.0f}s needs {factor:.2f}x tempo "
                               f"(cap {cap}). Shorten the script.")
        log(f"[voice] {dur:.1f}s -> tempo x{factor:.3f}")
        atempo(tmp, out_wav, factor)
        spans = [(a / factor, b / factor) for a, b in spans]
        dur = dur / factor
    else:
        os.replace(tmp, out_wav)
    if os.path.exists(tmp):
        os.remove(tmp)
    total = max(min_s, dur + tail)
    return {"engine": engine, "voice_seconds": round(dur, 3), "video_seconds": round(total, 3),
            "tempo": round(factor, 4), "speed": speed, "spans": [[round(a, 3), round(b, 3)] for a, b in spans]}


if __name__ == "__main__":
    import sys
    beats = json.load(open(sys.argv[1]))["beats"]
    print(build_voice(beats, sys.argv[2], "flite"))
