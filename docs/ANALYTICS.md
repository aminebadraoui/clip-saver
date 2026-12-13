# Analytics (PostHog funnel)

Free-tier PostHog. Everything is a no-op when the key is unset (tests, local dev).

## Config (env only, never commit a key)

| Where | Vars |
|---|---|
| Backend | `POSTHOG_KEY`, `POSTHOG_HOST` (default `https://us.i.posthog.com`) |
| Frontend (Vite build-time) | `VITE_POSTHOG_KEY`, `VITE_POSTHOG_HOST` |

## Events

| Event | Sent from | When | Properties |
|---|---|---|---|
| `signup` | web (`pages/RegisterPage.tsx`) | account created | `source` |
| `paywall_view` | web (`pages/SubscriptionPage.tsx`) | subscription page shown | `plan`, `source` |
| `checkout_start` | web (`SubscriptionPage`, `utils/creditsApi.ts`) | Stripe Checkout session created | `plan`/`pack`, `source` |
| `purchase` | backend Stripe webhook (`checkout.session.completed`, `services/analytics.py`) | paid subscription or credits pack | `plan`, `price_id`, `pack`, `source` |
| `activated` | web (`utils/storage.ts`) | first clip saved (once per user per browser) | `source` |

The PostHog project is shared between apps, so every event (web and backend) also carries `app: clip-saver`. Filter on it.

## Privacy rules

- Funnel events only: session replay, heatmaps, surveys, dead clicks and web vitals are off in `lib/analytics.ts`, whatever the shared project's settings say.
- `distinct_id` is the opaque DB user id. Never send email, name, clip URLs or titles.
- Properties are limited to plan / price id, credits pack and source (backend drops anything else).
- `purchase` carries a deterministic event uuid from the Stripe checkout id, so webhook retries are deduped by PostHog.

## Checking it works

PostHog > Activity > Live events, filter by the dev host / event name. (Not verifiable from CI.)
