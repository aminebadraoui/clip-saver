# Entitlements: what is free, what is paid

Source of truth is the backend. The client only mirrors it.

## Model

| | Free (signed in, no plan) | Paid (`subscription_status` is `active` or `trialing`) |
|---|---|---|
| Account, `/users/me`, billing and credit endpoints | yes | yes |
| Clips, notes, downloads, viral/trending, capture, cleanup, transcribe | no (403) | yes, rate limited |
| AI actions (ideation, lab extract/transcript, replicate model refresh) | no (403) | yes |
| Workflow execution | no (403) | yes, and needs enough credits |

- **Plan**: one Stripe subscription (`STRIPE_PRICE_ID`). The plan is `User.subscription_status`.
- **Displayed price**: the number users see ($29 / month) lives in one place, `PRO_PLAN` in
  `frontend/src/legal.ts`. Landing, Subscription and Terms pages read it. `STRIPE_PRICE_ID` must be the
  Stripe recurring **monthly** price for that amount (USD 29.00, one per month). Changing the Stripe price
  means changing `PRO_PLAN.price` in the same release, and vice versa. Stripe is what actually charges;
  the frontend value is display only.
- **Credits**: one-off packs (`routers/credits.py` `CREDIT_PACKAGES`), spent only by workflow execution.
  Credits do not unlock anything by themselves; a plan is required first. New accounts start with
  `credit_balance = 100` (model default); these are unusable without a plan.
- **Gate**: `auth.get_active_subscriber` (also used by `rate_limit.limited`). It runs before any handler work.

## Only Stripe grants anything

`POST /billing/webhook` verifies the Stripe signature (400 on a missing or bad one, 503 if the secret is unset), then:

- `customer.subscription.created|updated|deleted` set `subscription_status` and period fields.
- `checkout.session.completed` / `async_payment_succeeded` with `mode=payment`, `kind=credits`, paid, matching amount grant credits once per payment intent.
- `checkout.session.completed` for a subscription changes nothing; the subscription event does.

`/billing/sync` only refreshes cancel/period fields from Stripe. No other code path writes `subscription_status`
(enforced by `tests/test_entitlements.py`).

## Paid actions and their check

Every route in `PAID_ACTIONS` in `tests/test_entitlements.py`, plus `PROTECTED` in `tests/test_open_endpoints.py`,
is tested to answer 403 for a non-subscriber and 401 anonymously. Add new paid endpoints to those lists.

## Known gaps (not fixed here)

- Workflow credits are charged after the run, not reserved: concurrent runs can overspend, `llm_model`/`inpaint`/`remove_bg` nodes cost 0 credits, and unlisted Replicate models are priced at a flat 10.
- `/api/replicate/models/refresh` is open to any subscriber (docstring says admin only) and is not rate limited.
- Stripe events are applied without comparing `event.created`; only stale deletions of an older subscription id are ignored.
- `/billing/create-portal-session` adopts a Stripe customer found by email without verified email ownership.
