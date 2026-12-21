"""
music.py - a deterministic, royalty-free lo-fi bed generated from code.

Soft electric-piano seventh chords (sine + gentle 2nd harmonic, slow attack), a muted
bass note, a brushed hi-hat and a quiet vinyl crackle, at 76 bpm. Seeded, so the same
duration always gives the same audio. Loudness is set later in the mux (bed at -24 LUFS
under a -14 LUFS voice).
"""

from __future__ import annotations

import numpy as np

SR = 48000
BPM = 76
# Fmaj7 - Em7 - Dm7 - Cmaj7 (MIDI notes)
CHORDS = [[53, 57, 60, 64], [52, 55, 59, 62], [50, 53, 57, 60], [48, 52, 55, 59]]


def _hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def _env(n, attack=0.25, release=0.9):
    t = np.arange(n) / SR
    a = np.clip(t / attack, 0, 1)
    r = np.exp(-t / release)
    return a * (0.35 + 0.65 * r)


def lofi_bed(seconds: float, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    out = np.zeros((n, 2), np.float32)
    beat = 60.0 / BPM
    bar = beat * 4
    t_bar = 0.0
    k = 0
    while t_bar < seconds:
        chord = CHORDS[k % len(CHORDS)]
        i0 = int(t_bar * SR)
        L = min(int(bar * SR * 1.15), n - i0)
        if L <= 0:
            break
        t = np.arange(L) / SR
        env = _env(L)
        sig = np.zeros(L)
        for j, m in enumerate(chord):
            f = _hz(m + 12)
            ph = rng.uniform(0, 2 * np.pi)
            sig += (np.sin(2 * np.pi * f * t + ph) + 0.18 * np.sin(4 * np.pi * f * t + ph)) * (0.9 - 0.1 * j)
        sig *= env * 0.12 * (1 + 0.03 * np.sin(2 * np.pi * 0.8 * t))       # slow wobble
        bass = np.sin(2 * np.pi * _hz(chord[0] - 12) * t) * np.exp(-t / 1.2) * 0.16
        pan = 0.15 * np.sin(k)
        out[i0:i0 + L, 0] += (sig * (1 - pan) + bass)
        out[i0:i0 + L, 1] += (sig * (1 + pan) + bass)
        # brushed hats on the off-beats
        for q in range(8):
            th = t_bar + q * beat / 2 + beat / 4
            h0 = int(th * SR)
            hl = int(0.06 * SR)
            if h0 + hl >= n:
                continue
            noise = rng.standard_normal(hl) * np.exp(-np.arange(hl) / (0.012 * SR)) * 0.025
            out[h0:h0 + hl] += noise[:, None]
        t_bar += bar
        k += 1
    # vinyl crackle + a little hiss
    crackle = (rng.random(n) > 0.9993) * rng.standard_normal(n) * 0.08
    hiss = rng.standard_normal(n) * 0.0025
    out += (crackle + hiss)[:, None]
    # simple one-pole low-pass for warmth
    a = 0.18
    try:
        from scipy.signal import lfilter
        out = lfilter([a], [1, -(1 - a)], out, axis=0).astype(np.float32)
    except ImportError:
        for ch in range(2):
            y = out[:, ch].copy()
            for i in range(1, n):
                y[i] = y[i - 1] + a * (y[i] - y[i - 1])
            out[:, ch] = y
    # fade in/out
    f = int(0.8 * SR)
    ramp = np.linspace(0, 1, f)
    out[:f] *= ramp[:, None]
    out[-f:] *= ramp[::-1][:, None]
    return out / max(np.abs(out).max(), 1e-6) * 0.5


def write(path: str, seconds: float, seed: int = 7):
    import wave
    x = lofi_bed(seconds, seed)
    y = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(y.tobytes())
