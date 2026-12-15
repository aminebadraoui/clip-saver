import { test, expect, type Page } from '@playwright/test';
import { MAX_ONBOARDING_SCREENS, FIRST_CLIP_PATH } from '../src/lib/onboarding';

// Pins MNF-764: register -> first saved clip takes at most MAX_ONBOARDING_SCREENS screens.
// The API is mocked; the server-side entitlement gate (MNF-731) is mirrored: a user without a
// plan gets the paywall and cannot save clips until the (mocked) Stripe checkout completes.
// A "screen" is a full page the user must read or act on. Transient spinners and the
// redirect that carries them back from Stripe are not screens.

const API = 'http://localhost:3001';
const SHOTS = process.env.SHOTS_DIR; // optional: write screenshots for the PR evidence

async function mockApi(page: Page) {
  const state = { subscribed: false, clips: [] as unknown[] };
  const user = () => ({ id: 'u1', email: 'new@factory.test', subscription_status: state.subscribed ? 'active' : null, credit_balance: 100 });
  const json = (body: unknown, status = 200) => ({ status, contentType: 'application/json', body: JSON.stringify(body), headers: { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*' } });

  await page.route(`${API}/**`, async (route) => {
    const req = route.request();
    const { pathname } = new URL(req.url());
    if (req.method() === 'OPTIONS') return route.fulfill(json({}));
    if (pathname === '/auth/register') return route.fulfill(json({ id: 'u1', email: 'new@factory.test', access_token: 'tok', refresh_token: 'ref' }));
    if (pathname === '/users/me') return route.fulfill(json(user()));
    if (pathname.startsWith('/api/spaces')) return route.fulfill(json([{ id: 's1', name: 'Personal' }]));
    if (pathname === '/billing/create-checkout-session') return route.fulfill(json({ url: `http://localhost:5173/__stripe_checkout` }));
    if (pathname === '/billing/sync') return route.fulfill(json({ ok: true }));
    if (pathname === '/tags') return route.fulfill(json([]));
    if (pathname === '/clips' && req.method() === 'GET') return route.fulfill(json(state.clips));
    if (pathname === '/clips' && req.method() === 'POST') {
      if (!state.subscribed) return route.fulfill(json({ detail: 'Active subscription required' }, 403));
      state.clips.push(req.postDataJSON());
      return route.fulfill(json(req.postDataJSON()));
    }
    if (pathname === '/api/capture-thumbnail') return route.fulfill(json({}, 500));
    return route.fulfill(json([]));
  });
  await page.route('https://noembed.com/**', (r) => r.fulfill(json({ title: 'Test video', thumbnail_url: '' })));
  // Fake Stripe: paying flips the mock server to subscribed, then returns to the app like the real success_url.
  await page.route('http://localhost:5173/__stripe_checkout', async (route) => {
    state.subscribed = true;
    await route.fulfill({ status: 200, contentType: 'text/html', body: '<html><body><h1>Stripe Checkout (mock)</h1><script>setTimeout(()=>location.href="/subscription?session_id=cs_test_1",300)</script></body></html>' });
  });
  // The YouTube iframe is not needed for saving segments.
  await page.route(/^https:\/\/([\w.-]+\.)?(youtube(-nocookie)?\.com|ytimg\.com)\//, (r) => r.fulfill({ status: 200, contentType: 'text/html', body: '' }));
}

for (const vp of [{ name: '390', width: 390, height: 844 }, { name: '1440', width: 1440, height: 900 }]) {
  test(`register to first saved clip is at most ${MAX_ONBOARDING_SCREENS} screens @${vp.name}`, async ({ page }) => {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await mockApi(page);
    const screens: string[] = [];
    const shot = async (name: string) => { if (SHOTS) await page.screenshot({ path: `${SHOTS}/${String(screens.length).padStart(2, '0')}-${name}-${vp.name}.png` }); };
    const mark = async (name: string) => { screens.push(name); await shot(name); };

    // 1. Register
    await page.goto('/register');
    await page.getByLabel('Email').fill('new@factory.test');
    await page.getByLabel('Password', { exact: true }).fill('factory-test-pw');
    await page.getByLabel('Confirm Password').fill('factory-test-pw');
    await mark('register');
    await page.getByRole('button', { name: 'Register' }).click();

    // 2. Paywall (server gate: no plan, no clips)
    await expect(page.getByRole('heading', { name: 'Unlock Full Access' })).toBeVisible();
    await mark('paywall');
    await page.getByRole('button', { name: 'Subscribe Now' }).click();

    // 3. Stripe Checkout (external), returns via /subscription?session_id=... which redirects on to the creator
    await expect(page.getByRole('heading', { name: 'Stripe Checkout (mock)' })).toBeVisible();
    await mark('stripe-checkout');

    // 4. Clip creator: paste URL, fetch, add a segment, save
    await expect(page).toHaveURL(new RegExp(`${FIRST_CLIP_PATH}$`));
    await page.getByPlaceholder('https://www.youtube.com/watch?v=...').fill('https://www.youtube.com/watch?v=dQw4w9WgXcQ');
    await page.getByRole('button', { name: 'Fetch Video' }).click();
    await expect(page.getByText('Start Time')).toBeVisible();
    await page.locator('input[type=number]').nth(1).fill('10');
    await page.getByRole('button', { name: /Add/ }).first().click();
    await mark('create-clip');
    await page.getByRole('button', { name: 'Save All Segments' }).click();

    // 5. Save dialog; confirming it is the first saved clip (the aha moment)
    await expect(page.getByRole('heading', { name: /Save/ })).toBeVisible();
    await mark('save-dialog');
    await page.getByRole('button', { name: 'Save Clips' }).click();
    await expect(page.getByText('Clips saved successfully')).toBeVisible();
    await expect(page).toHaveURL(/\/dashboard/);

    expect(screens, `screens: ${screens.join(' > ')}`).toHaveLength(MAX_ONBOARDING_SCREENS);
    expect(screens.length).toBeLessThanOrEqual(MAX_ONBOARDING_SCREENS);
  });
}
