# MNF-763: PostHog funnel events from dev: status

Date: 2026-12-08. Result: NOT YET PROVEN. Blocked on a PostHog key and PostHog API access.

## Findings

- Coolify dev backend (`api-dev.clipcoba.com`, app `gw8c0s04woss04wksw44cc0w`, branch `dev`): no `POSTHOG_KEY` or `POSTHOG_HOST` env var set.
- Coolify dev frontend (`dev.clipcoba.com`, app `xg0o00k8gwoo88ckc00s8wow`, branch `dev`): no `VITE_POSTHOG_KEY` or `VITE_POSTHOG_HOST` set. These are build-time vars, so a rebuild is needed after adding them.
  So on dev all analytics are currently no-ops by design (docs/ANALYTICS.md).
- Bitwarden (`factory` project): no clip-saver PostHog key. Only unrelated keys exist (other apps' PostHog tokens).
- PostHog MCP returns `INVALID_API_KEY` ("Invalid access token"), so events cannot be queried either.
- Code wiring check (static): all events in docs/ANALYTICS.md have a call site.
  `signup` (RegisterPage), `paywall_view` and `checkout_start` (SubscriptionPage, creditsApi), `activated` (utils/storage.ts via `trackActivatedOnce`), `purchase` (backend billing webhook). `initAnalytics()` runs in `main.tsx`, `identify` in AuthContext.

## To finish

1. Store the clip-saver PostHog project token in Bitwarden (e.g. `CLIP_SAVER_DEV_POSTHOG_KEY`) and re-auth the PostHog MCP.
2. Set `POSTHOG_KEY`/`POSTHOG_HOST` on the backend and `VITE_POSTHOG_KEY`/`VITE_POSTHOG_HOST` on the frontend in Coolify dev, then redeploy both.
3. Walk sign-up, paywall view, `activated` as the test user; query PostHog and paste event names + timestamps here.

Checklist line "Funnel events arrive in PostHog": NOT ready to tick.

Update 2026-12-13: keys are set and capture is proven on dev, read-back still pending. See MNF-729.md.
