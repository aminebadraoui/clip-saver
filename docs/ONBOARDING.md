# Onboarding: register to first saved clip (aha moment)

Budget: at most **5 screens** (`MAX_ONBOARDING_SCREENS` in `frontend/src/lib/onboarding.ts`), pinned by
`frontend/e2e/onboarding-path.spec.ts` (`cd frontend && npm run e2e`, runs at 390 and 1440 px, API mocked).

A screen is a full page the user must read or act on. Spinners and the automatic return from Stripe are not screens.

| # | Screen | Notes |
|---|---|---|
| 1 | Register | email + password |
| 2 | Paywall (`/dashboard` without a plan) | server gate (MNF-731): no plan, no clips |
| 3 | Stripe Checkout | external |
| 4 | Clip creator (`/create`) | paste URL, fetch, add segment; reached straight from checkout |
| 5 | Save dialog | confirming it saves the first clip (`activated` event) |

Before MNF-764 the path was 8 screens: register, paywall, Stripe, `/subscription` "verifying" page (1 s+ delay),
empty dashboard, creator, save dialog, then clips list (post-save navigated to `/?filter=clip`, which bounced via the landing page).
Cut: return from Stripe goes straight to `/create`; the dashboard detour is gone.

There are no optional profile steps in the flow today; keep it that way (put new ones in Settings).
Entitlement and free-credit rules are server side (`docs/ENTITLEMENTS.md`) and untouched.
