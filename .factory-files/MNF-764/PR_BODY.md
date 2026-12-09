## MNF-764: Onboarding reaches the aha moment in 5 screens or fewer

### Measured flow (register to first saved clip)
Before: **8 screens**: Register, Paywall, Stripe, `/subscription` "verifying" page, empty Dashboard, Clip creator, Save dialog, Clips list (post-save went to `/?filter=clip`, which bounced through the landing page).
After: **5 screens**: Register, Paywall, Stripe Checkout, Clip creator, Save dialog (saving there is the first saved clip). Screenshots at 390 and 1440 in `.factory-files/MNF-764/` (01..05).

### Plan
1. Read App.tsx, auth, SubscriptionPage, CreateClipPage, SaveClipModal, ENTITLEMENTS.md; count screens.
2. Return from Stripe goes straight to `/create` instead of the dashboard (also fixes the redirect only firing for `active`, not `trialing`).
3. Post-save and Back go to `/dashboard`, not `/`. Removed the debug block from the creator page.
4. Pin the path with a Playwright spec (mocked API, mirrors the 403 gate), 390 and 1440.
5. Document in `docs/ONBOARDING.md`.

### Changes
- `SubscriptionPage.tsx`: after checkout verifies, `navigate('/create')` (no 1-1.5 s timers, uses `isSubscribed`).
- `CreateClipPage.tsx`: navigation fixes, debug panel removed, `any` typed.
- `src/lib/onboarding.ts`: `MAX_ONBOARDING_SCREENS = 5`, `FIRST_CLIP_PATH`.
- `e2e/onboarding-path.spec.ts`, `playwright.config.ts`, `npm run e2e`, `@playwright/test` devDependency.
- No backend changes; MNF-731 gate and credit rules untouched.

### Decisions made
- No optional profile steps exist in the flow, so nothing to defer to settings; documented to keep it that way.
- Kept the paywall screen (shows price before Stripe); did not auto-jump to Stripe.
- A "screen" = full page needing user attention; the spinner on return from Stripe and the dialog's confirmation toast are not counted separately. The save dialog is counted as a screen (conservative).
- Count ends at save success; the dashboard after save is not part of the path.
- Mobile layout of the creator page (390px) is cramped (sidebar, tiny time inputs); noted, out of scope.

### Test results
- `npm run e2e`: 2 passed (390, 1440).
- `tsc -b` clean, `vite build` ok. `eslint`: 166 errors repo-wide vs 167 on baseline (pre-existing, none in changed files added).
- No frontend unit test runner exists in the repo; backend untouched.

Closes MNF-764

Factory-Worker: MNF-764
