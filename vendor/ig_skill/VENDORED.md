# Vendored: instagram-agent-skill

- Upstream: https://github.com/Jakeschincariol/instagram-agent-skill
- Commit: d03c56bb598be770c60b201f94237e5d1a4268a6
- License: MIT (see `LICENSE` in this folder)

| File | Upstream path |
|---|---|
| hooks.json, hookscore.py, beats.py | skills/ig-reel/ |
| caption.py | skills/ig-caption/ |
| slop.json, humanize.py, detect.py | skills/ig-human/ |
| swipe.py | skills/ig-viral/ |
| templates/voice.md | templates/ |

## Local changes

Only one: `swipe.py` looked for `../ig-reel/hooks.json` and `../ig-reel/hookscore.py`.
The files sit flat here, so both paths now point at this folder. Every other file is
byte-for-byte upstream. The pipeline imports these modules as libraries
(`src/gates.py`) instead of editing them, so updating means re-copying the files.
