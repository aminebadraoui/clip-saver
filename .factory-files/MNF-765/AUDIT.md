# MNF-765 audit: money-path lines 2, 3, 4

Audited at `dev` a8ef253 plus one new test file change. Backend: `cd backend && python -m pytest tests -q` gives **152 passed** (130 before; +22 added here). No secrets used, production not touched.

## Line 2: Entitlement gates the core action
**Verdict: evidence**

- Rule: `auth.get_active_subscriber` (backend/auth.py:72) returns 403 "Active subscription required" unless `subscription_status` is `active` or `trialing`. Free vs paid table: docs/ENTITLEMENTS.md.
- Free is gated: `tests/test_entitlements.py::test_paid_action_rejects_non_subscriber_before_work` (12 routes, 403, and the free user has credits > 0), `::test_paid_action_requires_login` (401), `::test_paid_action_routes_are_registered_with_the_gate`. Broader protected set: `tests/test_open_endpoints.py`. All pass.
- Paid is not gated: gap found, since no test called the gated routes as a paying user. Added `tests/test_entitlements.py::test_paid_user_passes_the_gate` (11 routes x `active`/`trialing` = 22 cases, none returns 401/403). `/api/replicate/models/refresh` is excluded because it would call Replicate for real; its gate is covered by the registration test. Also `test_open_endpoints.py::test_transcribe_limits_input_and_runs_for_subscriber`. All pass.
- Client mirror: `SubscriptionGuard` in frontend/src/App.tsx:71 wraps dashboard, create, ideation etc.; `/settings` and `/subscription` stay open. The server is the real gate.
- Still open: nothing for the gate itself. Known gaps already listed in docs/ENTITLEMENTS.md (credit overspend, refresh not admin-only).

## Line 3: Stripe test mode
**Verdict: open** (code exists and is tested with mocks; nothing proven against Stripe test mode)

In code:
- Checkout session: `POST /billing/create-checkout-session` (backend/routers/billing.py:32), creates the Stripe customer, price from `STRIPE_PRICE_ID` (billing.py:56). Credit packs: `routers/credits.py:137`.
- Customer portal: `POST /billing/create-portal-session` (billing.py:113).
- Webhook signature: `POST /billing/webhook` (billing.py:230): 503 if secret unset, 400 if header missing, `stripe.Webhook.construct_event` at billing.py:239. Tests: `test_billing_credits.py::test_webhook_rejects_bad_or_missing_signature`, `test_entitlements.py::test_forged_subscription_event_is_rejected`, `::test_webhook_refuses_everything_when_secret_unset`. Pass.
- Entitlement stored server-side: `User.subscription_status` written only by the webhook handler (billing.py:357); enforced by `test_only_the_webhook_handler_writes_subscription_status`, `test_no_route_can_grant_a_plan_besides_the_webhook`, `test_checkout_session_completed_never_activates_a_plan`, `test_subscription_events_drive_the_plan`, `test_sync_endpoint_cannot_activate_a_plan`. Pass.

Unproven / open:
- No test or live call exercises `create-checkout-session` or `create-portal-session` (only the credit-pack purchase and webhooks are tested; no `portal` in tests/).
- Stripe test-mode products/prices, a real Checkout, the portal and the dev webhook were not run. The dev Stripe test webhook is MNF-659 (waits on a key). Not attempted.
- Dev Stripe key/price/webhook-secret values were not read or printed.

## Line 4: Landing page with pricing, sign-up and legal pages
**Verdict: evidence on a local production build; dev deploy unchecked** (open for the dev URL)

- The dev frontend URL is not in the repo or docs/ (only production hosts clipcoba.com / api.clipcoba.com appear, in backend/main.py CORS and extension/; not used). So nothing could be curled on the dev deploy.
- Instead: `cd frontend && npm ci && npm run build && vite preview`, then Playwright against `localhost:4173` (routes in frontend/src/App.tsx:52-61):

| Route | HTTP | Page |
|---|---|---|
| `/` | 200 | "Turn inspiration into viral scripts with AI." with `#pricing` section (Pro, $29/month, Sign up) |
| `/terms` | 200 | "Terms of Service" |
| `/privacy` | 200 | "Privacy Policy" |
| `/privacy-policy` | 200 | "Privacy Policy" |
| `/support` | 200 | "Support" |
| `/register` | 200 | sign-up form |
| `/login` | 200 | login form |

- Sign-up link: clicking the pricing "Sign up" button navigated to `/register`. Landing nav/hero use `navigate('/register')` (LandingPage.tsx:41, 85, 154). Footer links: `/terms`, `/privacy`, `/support`.
- Caveat: this is a client-rendered SPA, so a plain curl returns 200 for any path; the table above is from rendered content.
- Earlier screenshots: .factory-files/MNF-732/.

## Gaps and suggested issues
1. Dev URLs undocumented. Suggest: "Document dev frontend and API URLs (Coolify) in docs/, so audits can curl dev."
2. Dev deploy not checked for line 4. Suggest: "Curl dev frontend /, /terms, /privacy, /support, /register and confirm 200 with content."
3. No tests for subscription checkout and portal session creation. Suggest: "Add mocked-Stripe tests for /billing/create-checkout-session and /billing/create-portal-session."
4. Landing price ($29) is hardcoded and not tied to `STRIPE_PRICE_ID`. Suggest: "Confirm the test-mode Stripe price matches the $29/month shown on the landing page."
5. Stripe test-mode end to end (checkout, portal, webhook delivery to dev) unproven. Suggest: covered by MNF-659; run it once the key lands.
6. `unlock_prod_subscription.py` and `stripe.tar.gz` sit in the repo root; the script hardcodes a personal email and the prod API URL. Suggest: "Remove or relocate the one-off prod unlock script and stripe.tar.gz."
