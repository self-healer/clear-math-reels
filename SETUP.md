# Setup

This gets the factory from "dry runs on GitHub" to "posting a Reel every day at 17:00 UTC".
Everything runs in GitHub Actions; nothing needs to stay on your computer.

Order: GitHub repo → dry run → Cloudflare R2 → Meta app and token → secrets → comment-to-DM rule → go live.

---

## 0. Push the repo and do a dry run (5 minutes)

1. Create a **private** GitHub repo and push this project to `main`.
2. **Settings → Actions → General → Workflow permissions:** choose *Read and write permissions*.
   The workflows commit `data/` and `logs/` back to `main`. If `main` has branch protection, allow
   GitHub Actions to bypass it, or the commit step fails.
3. **Actions → daily-reel → Run workflow**, tick *Dry run*.
   The first run builds the Docker image (about 5 minutes; later runs use the cache). You get:
   - a `reel-<run id>` artifact with `reel.mp4`, `caption.txt`, `render_report.json`
   - a commit on `main` with `data/history.json`, `data/runs/<date>_<topic>.json`, `logs/<date>.log`

With no secrets set, the run uses the built-in scripts and a robotic offline placeholder voice
(flite), uploads nothing and posts nothing. Add `ELEVENLABS_API_KEY` (step 3) and every run,
dry runs included, uses the ElevenLabs voice. Reels are only ever posted with ElevenLabs.

---

## 1. Cloudflare R2 (video hosting for the Graph API)

Instagram's servers download the video from a public HTTPS URL, so each reel is uploaded to R2 first.

1. Cloudflare dashboard → **R2 Object Storage → Create bucket**, e.g. `clear-math-reels`.
2. Make objects fetchable, one of:
   - **Public URL (simplest):** bucket → *Settings → Public access* → enable the `r2.dev` subdomain,
     or connect a custom domain. Put that base URL in the `R2_PUBLIC_BASE_URL` variable,
     e.g. `https://pub-xxxx.r2.dev`.
   - **Private bucket:** leave `R2_PUBLIC_BASE_URL` empty. The publisher then sends a presigned
     URL valid for 6 hours.
3. **R2 → Manage API tokens → Create API token** with *Object Read & Write*, limited to this
   bucket. Keep the **Access Key ID** and **Secret Access Key**. Your **Account ID** is on the R2
   overview page.
4. Optional: bucket → *Settings → Object lifecycle rules* → delete objects under `reels/` after
   7 days. Instagram keeps its own copy once published.

---

## 2. Meta Developer App and access token

You need an Instagram **professional** account (Business or Creator). Pick **one** login type and
set the `IG_AUTH` variable to match.

### Option A: Instagram API with Instagram Login (`IG_AUTH=instagram`, simplest)

1. <https://developers.facebook.com> → **My Apps → Create app** → use case
   *Manage messaging & content on Instagram* → app type *Business*.
2. In the app: **Instagram → API setup with Instagram login**.
   - Add your Instagram account under *Generate access tokens* and log in.
   - Permissions: `instagram_business_basic`, `instagram_business_content_publish`,
     `instagram_business_manage_insights`.
   - Click **Generate token**. This gives a long-lived token (60 days).
3. Get your Instagram user id:
   ```bash
   curl -s "https://graph.instagram.com/v24.0/me?fields=user_id,username" -H "Authorization: Bearer $TOKEN"
   ```
   `user_id` → `IG_USER_ID`.

### Option B: Instagram API with Facebook Login (`IG_AUTH=facebook`, the default)

1. Your Instagram professional account must be linked to a Facebook Page.
2. Create the app as above, add **Instagram API with Facebook Login** (*Facebook Login for Business*).
3. In **Graph API Explorer**, pick your app and request `instagram_basic`,
   `instagram_content_publish`, `instagram_manage_insights`, `pages_show_list`,
   `pages_read_engagement` (and `business_management` if your Page is in a Business portfolio).
   Generate a user token.
4. Exchange it for a long-lived token (60 days):
   ```bash
   curl -s "https://graph.facebook.com/v24.0/oauth/access_token?grant_type=fb_exchange_token&client_id=$APP_ID&client_secret=$APP_SECRET&fb_exchange_token=$SHORT_TOKEN"
   ```
5. Find the Instagram user id:
   ```bash
   curl -s "https://graph.facebook.com/v24.0/me/accounts?fields=name,instagram_business_account" -H "Authorization: Bearer $LONG_TOKEN"
   ```
   `instagram_business_account.id` → `IG_USER_ID`.

**App mode:** while only your own account (where you are an app admin, developer or tester) uses
the app, development mode with standard access is normally enough. You only need App Review if
other people's accounts will use it. Meta changes these rules from time to time, so check the
app dashboard if a permission shows as unavailable.

**Graph API version:** the code defaults to `v24.0`. Set the `GRAPH_API_VERSION` variable to move
to a newer one.

### Token refresh (automatic)

`refresh-token.yml` runs on the 1st of every month and writes the refreshed token back into the
`IG_ACCESS_TOKEN` secret. For that it needs `GH_PAT`: a **fine-grained personal access token**
limited to this repo, with **Secrets: Read and write** permission. Option B also needs
`META_APP_ID` and `META_APP_SECRET`. Only the expiry date is committed, in `data/token_state.json`.

---

## 3. GitHub Secrets and Variables

**Settings → Secrets and variables → Actions.**

| Secret | Needed for | Notes |
|---|---|---|
| `IG_USER_ID` | publish, audit | from step 2 |
| `IG_ACCESS_TOKEN` | publish, audit, refresh | long-lived token |
| `R2_ACCOUNT_ID` | publish | Cloudflare account id |
| `R2_ACCESS_KEY_ID` | publish | R2 API token |
| `R2_SECRET_ACCESS_KEY` | publish | R2 API token |
| `ELEVENLABS_API_KEY` | the voice | used for every run; live mode refuses to post without it |
| `ANTHROPIC_API_KEY` | LLM scripts | optional: without it the checked built-in scripts are used |
| `GH_PAT` | token refresh | fine-grained, Secrets: read and write |
| `META_APP_ID`, `META_APP_SECRET` | token refresh, Option B only | |

| Variable | Default | Notes |
|---|---|---|
| `PUBLISH_MODE` | `dry_run` | set to `live` to post |
| `IG_AUTH` | `facebook` | `instagram` for Option A |
| `R2_BUCKET` | none | bucket name |
| `R2_PUBLIC_BASE_URL` | empty | empty = presigned URLs |
| `ELEVENLABS_VOICE_ID` | `n2I64xSonfKNx53MHhcF` | Valerius (calm, clear narrator). In ElevenLabs, open Voices → Voice Library, search "Valerius" and click **Add to My Voices** once, or set another voice's ID here |
| `ELEVENLABS_MODEL_ID` | `eleven_multilingual_v2` | |
| `ELEVENLABS_SPEED` | `1.1` | Narration speed, 0.7-1.2. Raise it if runs fail with "voiceover is too long" |
| `GRAPH_API_VERSION` | `v24.0` | |
| `ANTHROPIC_MODEL` | `claude-opus-5-5` | |

---

## 4. Comment-to-DM rule (5 minutes)

Every reel ends with "Comment SHEET / TAX / HOUSE / BUDGET". A DM tool replies to that comment with
the link. Message text for each keyword is in `config/offers.json` → `dm_message`. Replace
`{url}` and `{referral_url}` with your real links.

### ManyChat

1. Sign up at manychat.com and connect your Instagram professional account. In the Instagram app:
   *Settings → Messages and story replies → Message controls → Connected tools → Allow access to
   messages* must be on.
2. **Automation → New automation → Start from scratch.**
3. Trigger: **User comments on your Post or Reel** → *Any post or reel* → *Comment contains a
   specific word* → `SHEET`.
4. Optional: tick *Reply to their comment publicly* with a short line such as "Sent, check your DMs".
5. Action: **Send message** → paste the `SHEET` `dm_message` and add a link button to the sheet.
   Keep the `#ad` line in any message that carries a referral link.
6. **Set live**, then duplicate the automation for `TAX`, `HOUSE` and `BUDGET`.
7. From a second account, comment `TAX` on any reel and check that the DM arrives.

### LinkDM (alternative)

1. Sign up at linkdm.com and connect Instagram (same *Allow access to messages* setting).
2. **New automation → Comment to DM →** *All posts* → keyword `SHEET`.
3. Paste the `dm_message`, add the link, turn on the optional public reply, **Save and activate**.
4. Repeat for `TAX`, `HOUSE`, `BUDGET`, and test from a second account.

---

## 5. Go live

1. Replace every `REPLACE_ME` in `config/offers.json` with your product and referral links. Live
   publishing refuses to post a reel whose offer still has a placeholder.
2. **Actions → preflight → Run workflow.** It checks every secret, opens your offer links, tests
   the ElevenLabs key and quota, reads your Instagram account and its publishing quota with the
   token, and uploads a test file to R2 and fetches it the way Instagram will (then deletes it).
   Nothing is posted. The run's summary page shows a table; fix every ❌ and run it again.
3. Set the variable `PUBLISH_MODE=live`.
4. **Actions → daily-reel → Run workflow** (not a dry run) once while you watch. The log shows the
   container id, the `FINISHED` poll and the permalink.
5. From then on it runs daily at 17:00 UTC. `weekly-audit` (Mondays) pulls Insights into
   `data/performance_memory.json`, and the next scripts and topic picks lean toward what worked.

GitHub turns off scheduled workflows in a repo with no activity for 60 days. The daily bot
commits count as activity, so that should not happen while runs succeed.

---

## Running locally

```bash
pip install -r requirements.txt
```

```bash
npm install
```

```bash
python -m src.pipeline --dry-run
```

```bash
python -m pytest -q tests
```

Or with Docker:

```bash
docker build -t clear-math-reels .
```

```bash
docker run --rm -v "$PWD:/app" clear-math-reels python3 -m src.pipeline --dry-run
```

You also need ffmpeg built with flite (Ubuntu 24.04's `ffmpeg` package is), Node 18 or newer,
and the Inter and JetBrains Mono fonts (`fonts-inter`, `fonts-jetbrains-mono`).

## Compliance notes

- Every caption ends with the educational line from `config/offers.json`. Captions whose offer
  carries a referral get `#ad` on the first line plus a plain-language disclosure.
- The math is example math with the assumptions printed on screen and in the caption. No
  security, fund or stock is ever named or recommended. `config/voice.md` lists what is off limits.
- Tax numbers are simplified estimates (see each topic's assumptions). Keep the "check with a tax
  professional" line in the TAX DM.
