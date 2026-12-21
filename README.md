# Clear Math reels

An automated Instagram Reels factory for visual, spreadsheet-backed personal-finance math for young
professionals, solo freelancers and first-time homebuyers. It is educational math only: no stock
picks and no personal financial advice.

Every day at 17:00 UTC a GitHub Actions run:

1. **Picks a topic** from `data/topics.json` (30 calculations). The pick is weighted by what performed
   well and skips anything posted recently.
2. **Computes the numbers in code** with `src/math_models.py`. Every number that is spoken, captioned
   or charted is a computed `Fact`, and the writer only uses `{{placeholders}}`.
3. **Writes the script** with `src/script_engine.py`, using Claude, or a checked built-in script when
   no key is set. Five hooks are scored with `hookscore.py` (≥ 75, no dealbreakers). Then
   `beats.py` (hook ≤ 3s, every beat ≤ 4s, loop), `humanize.py` + `detect.py` (PASS),
   `caption.py` (first line ≤ 125 chars, ≤ 5 hashtags, one keyword CTA) and a number trace run,
   with up to 3 rewrites.
4. **Renders** with `src/render/`: ElevenLabs voice (the offline flite voice only stands in when no key is set), then faster-whisper word
   timing, then Playwright frames at 1080x1920 and 30 fps (spreadsheet with live formula bar,
   compounding curves, waterfalls, bars, hero numbers; the picture changes at least every 3s),
   then a lo-fi bed and a -14 LUFS mix, then H.264/AAC `+faststart`, then ffprobe checks.
5. **Publishes** with `src/publish.py`: upload to Cloudflare R2, then `POST /{IG_USER_ID}/media`,
   poll until `FINISHED`, then `POST /media_publish`. `PUBLISH_MODE=dry_run|live`.
6. **Logs** to `data/history.json`, `data/runs/` and `logs/`, committed back to `main`.

On Mondays `src/audit.py` pulls Insights and ranks reels by outlier multiple plus saves and shares
into `data/performance_memory.json`, which biases hooks and topic picks. Once a month
`src/refresh_token.py` refreshes the Meta token.

Setup: **[SETUP.md](SETUP.md)**.

## Layout

```
config/voice.md            "Clear Math" voice guide (calm, analytical, anti-clickbait)
config/offers.json         SHEET / TAX / HOUSE / BUDGET offers, DM text, #ad disclosure
data/topics.json           30 topics -> math model + params + offer + hashtags
vendor/ig_skill/           vendored checks from Jakeschincariol/instagram-agent-skill (MIT)
src/math_models.py         deterministic finance math (PMT, amortization, FV, SE tax, ...)
src/stories.py             built-in scripts (placeholders only)
src/gates.py               wrappers around the vendored checks + number tracing
src/script_engine.py       hooks -> script -> caption, gate loop, Claude writer
src/render/                speech, align, timeline, template.html, frames.cjs, music, mux, verify
src/meta.py, publish.py    Graph API client, R2 upload, publishing
src/audit.py               weekly Insights -> performance memory
src/refresh_token.py       monthly token refresh
src/pipeline.py            the daily run
.github/workflows/         daily-reel, weekly-audit, refresh-token, preflight (go-live check)
```

## Quick commands

```bash
python -m src.pipeline --dry-run
```

```bash
python -m src.script_engine --topic freelance-3-buckets
```

```bash
python -m src.render.render --topic rent-vs-buy-400k --dry-run --stills
```

```bash
python -m src.render.verify out/<run>/reel.mp4
```

```bash
python -m src.audit --dry-run
```
