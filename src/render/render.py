"""
render.py - script package -> finished 1080x1920 reel.

    python -m src.render.render --topic freelance-3-buckets --dry-run [--theme light|dark] [--stills]

Steps: voice (ElevenLabs; flite only when no ELEVENLABS_API_KEY is set) -> word timing (faster-whisper, or
proportional fallback) -> timeline -> Playwright frames (30 fps) -> lo-fi bed -> mix to
-14 LUFS -> mux (H.264/AAC, +faststart) -> ffprobe verification.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time

from src.render import align, music, mux, speech, timeline, verify

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FRAMES_JS = os.path.join(ROOT, "src", "render", "frames.cjs")


def pick_theme(seed: str | None = None) -> str:
    """Alternate light/dark by day so the grid has rhythm; override with REEL_THEME."""
    forced = os.environ.get("REEL_THEME")
    if forced in ("light", "dark"):
        return forced
    day = dt.date.today().toordinal()
    return "light" if day % 2 == 0 else "dark"


def voice_engine() -> str:
    """ElevenLabs is the voice. flite only stands in when there is no key (or VOICE_ENGINE=flite
    forces it for an offline test); dry runs use ElevenLabs too, they just never post."""
    if os.environ.get("VOICE_ENGINE", "").lower() == "flite":
        return "flite"
    return "elevenlabs" if os.environ.get("ELEVENLABS_API_KEY") else "flite"


def render(pkg, result, topic: dict, out_dir: str, dry_run: bool, theme: str | None = None,
           stills: bool = False, log=print) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(ROOT, "config", "offers.json")) as fh:
        offers = json.load(fh)
    theme = theme or pick_theme()
    t0 = time.time()

    engine = voice_engine()
    if engine == "flite":
        log("[render] ELEVENLABS_API_KEY not set: using the offline flite placeholder voice "
            "(fine for a dry run, never posted live)")
    voice_wav = os.path.join(out_dir, "voice.wav")
    voice = speech.build_voice(pkg.beats, voice_wav, engine, log=log)
    log(f"[render] voice: {engine}, {voice['voice_seconds']}s speech, {voice['video_seconds']}s video")

    words, method = align.align(pkg.beats, voice["spans"], voice_wav)
    log(f"[render] word timing: {method}")

    tl = timeline.build(topic, pkg, result, words, voice, theme, offers)
    tl_path = os.path.join(out_dir, "timeline.json")
    with open(tl_path, "w") as fh:
        json.dump(tl, fh, indent=1)
    log(f"[render] timeline: {len(tl['beats'])} beats, {tl['stats']['visual_events']} visual events, "
        f"max gap {tl['stats']['max_visual_gap_s']}s")
    spoken = [round(b - a, 2) for a, b in voice["spans"]]
    long_beats = [i for i, d in enumerate(spoken) if d > 4.0]
    tl["stats"]["spoken_beat_seconds"] = spoken
    tl["stats"]["spoken_beats_over_4s"] = long_beats
    if long_beats:
        log(f"[render] note: spoken beats {long_beats} run over 4s with the {engine} voice "
            f"(script estimate passed beats.py; visuals still change every <= {timeline.MAX_GAP_S:.0f}s)")

    if stills:
        times = [round(b["start"] + 0.9 * (b["end"] - b["start"]), 2) for b in tl["beats"]]
        subprocess.run(["node", FRAMES_JS, tl_path, os.path.join(out_dir, "still.png"),
                        "--still", ",".join(map(str, times))], check=True, capture_output=True)

    silent = os.path.join(out_dir, "video_silent.mp4")
    subprocess.run(["node", FRAMES_JS, tl_path, silent, "--fps", "30"], check=True)

    bed_wav = os.path.join(out_dir, "bed.wav")
    music.write(bed_wav, tl["duration"] + 0.5, seed=sum(map(ord, topic["id"])))
    mixed = os.path.join(out_dir, "mix.wav")
    mux.mix(voice_wav, bed_wav, mixed, tl["duration"], out_dir)
    final = os.path.join(out_dir, "reel.mp4")
    mux.mux(silent, mixed, final, tl["duration"])
    for f in (silent, bed_wav, os.path.join(out_dir, "voice_norm.wav"), os.path.join(out_dir, "bed_norm.wav"),
              os.path.join(out_dir, "premix.wav")):
        if os.path.exists(f):
            os.remove(f)

    report = verify.verify(final)
    report.update({"engine": engine, "alignment": method, "theme": theme, "tempo": voice["tempo"],
                   "timeline": tl["stats"], "render_seconds": round(time.time() - t0, 1), "path": final})
    with open(os.path.join(out_dir, "render_report.json"), "w") as fh:
        json.dump(report, fh, indent=2)
    log(f"[render] verify: {'PASS' if report['ok'] else 'FAIL'} {json.dumps(report['facts'])}")
    return report


def main():
    from src import script_engine
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--source", default="auto", choices=["auto", "llm", "builtin"])
    ap.add_argument("--theme", choices=["light", "dark"])
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    topic = script_engine.find_topic(a.topic)
    source = "builtin" if a.dry_run and a.source == "auto" and not os.environ.get("ANTHROPIC_API_KEY") else a.source
    pkg, result = script_engine.generate(topic, source=source)
    out = a.out or os.path.join(ROOT, "out", f"{dt.date.today().isoformat()}_{topic['id']}")
    rep = render(pkg, result, topic, out, a.dry_run, a.theme, a.stills)
    sys.exit(0 if rep["ok"] else 1)


if __name__ == "__main__":
    main()
