# Backend environment variables added or changed by MNF-366

## Required

| Variable | What it is | If missing |
|---|---|---|
| `SECRET_KEY` | JWT signing key, at least 32 characters (`openssl rand -hex 32`). Changing it signs everyone out: access tokens die at once, refresh tokens still work and mint new ones. | API refuses to start. |
| `REPLICATE_WEBHOOK_SIGNING_SECRET` | `whsec_…` from Replicate (`GET https://api.replicate.com/v1/webhooks/default/secret`). | `/api/webhooks/replicate` answers 503, so ideation jobs never complete. |
| `STRIPE_SECRET_KEY` | Existing. Now also used for one-off credit checkouts. | `/api/credits/purchase` answers 503. |
| `STRIPE_WEBHOOK_SECRET` | Existing. The webhook is now the only way credits are added. | `/billing/webhook` answers 503. |
| `SCRAPECREATORS_API_KEY` | Existing. `test_scrape.py` no longer has a fallback. | The script exits. |

**Stripe dashboard:** the `/billing/webhook` endpoint must also be subscribed to
`checkout.session.completed` and `checkout.session.async_payment_succeeded`.
Without them a paid credit pack is never credited.

## Optional limits (defaults in `backend/rate_limit.py` and `backend/main.py`)

| Variable | Default | Meaning |
|---|---|---|
| `RATE_LIMIT_INFO` | `30,300,1000` | Each `RATE_LIMIT_*` is `per user per minute, per user per day, all users per day`. |
| `RATE_LIMIT_DOWNLOAD` | `3,20,100` | yt-dlp downloads |
| `RATE_LIMIT_PROGRESS` | `60,2000,20000` | download progress stream |
| `RATE_LIMIT_CAPTURE` | `20,200,1000` | thumbnail capture (yt-dlp + ffmpeg) |
| `RATE_LIMIT_CLEANUP` | `30,200,2000` | temp file delete |
| `RATE_LIMIT_VIRAL` | `5,40,1000` | viral search requests |
| `RATE_LIMIT_VIRAL_QUOTA` | `2,3,18` | viral searches that reach YouTube (cache misses, 400+ quota units each) |
| `RATE_LIMIT_TRENDING` | `20,200,5000` | trending keywords |
| `RATE_LIMIT_TRANSCRIBE` | `5,50,500` | Replicate Whisper |
| `MAX_DOWNLOAD_BYTES` | `524288000` | per downloaded format |
| `MAX_DOWNLOAD_SECONDS` | `3600` | longest downloadable video |
| `MAX_CONCURRENT_DOWNLOADS` | `3` | |
| `MAX_CONCURRENT_CAPTURES` | `3` | |
| `MAX_TRANSCRIBE_BYTES` | `26214400` | audio upload size |

Limits are kept in memory in the single uvicorn process and reset on restart.

## Sentry (MNF-729)

| Variable | Where | Meaning |
|---|---|---|
| `SENTRY_DSN` | backend | Sentry DSN. Unset = Sentry off (no-op). `send_default_pii` is always false. |
| `APP_ENV` (or `ENV`) | backend | Sentry environment tag (`development`, `dev`, `production`). Also disables `/api/health/sentry-test` when `production`. |
| `SENTRY_RELEASE`, `SENTRY_TRACES_SAMPLE_RATE` | backend | Optional. Traces default to 0. |
| `VITE_SENTRY_DSN` | frontend (build time) | Sentry DSN for the web app. Unset = off. |
| `VITE_APP_ENV` | frontend (build time) | Sentry environment; defaults to the Vite mode. |

Proof an error arrives (non-production only):
`curl -X POST $API/api/health/sentry-test -H "Authorization: Bearer $TOKEN"` (any signed-in user) returns 500 and one event in Sentry.
