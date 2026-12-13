import posthog from 'posthog-js';

// Funnel analytics (see docs/ANALYTICS.md). No-op unless VITE_POSTHOG_KEY is set.
// Properties must never contain PII: only opaque ids, plan/price ids, pack ids, source.
export type FunnelEvent = 'signup' | 'paywall_view' | 'checkout_start' | 'activated';
export type EventProps = { plan?: string; price_id?: string; pack?: string; source?: string };

const KEY = import.meta.env.VITE_POSTHOG_KEY as string | undefined;
const HOST = (import.meta.env.VITE_POSTHOG_HOST as string | undefined) || 'https://us.i.posthog.com';

// The PostHog project is shared between apps: every event says which app sent it.
const APP_PROPS = { app: 'clip-saver' };

let ready = false;

export const analyticsEnabled = () => Boolean(KEY);

export function initAnalytics(): void {
    if (!KEY || ready) return;
    posthog.init(KEY, {
        api_host: HOST,
        autocapture: false,
        capture_pageview: false,
        // Funnel events only. The shared project can switch these on remotely, and they
        // would record page content (clip titles, URLs), so they are off here.
        disable_session_recording: true,
        disable_surveys: true,
        enable_heatmaps: false,
        capture_dead_clicks: false,
        capture_performance: { web_vitals: false, network_timing: false }, // `false` alone is ignored
        person_profiles: 'identified_only',
    });
    posthog.register(APP_PROPS);
    ready = true;
}

export function identify(userId: string): void {
    if (ready && userId) posthog.identify(String(userId));
}

export function resetAnalytics(): void {
    if (!ready) return;
    posthog.reset();
    posthog.register(APP_PROPS); // reset() drops registered properties
}

export function track(event: FunnelEvent, props: EventProps = {}): void {
    if (!ready) return;
    try {
        posthog.capture(event, props);
    } catch {
        // analytics must never break the app
    }
}

/** `activated` = first clip saved; fires once per user per browser. */
export function trackActivatedOnce(userId: string | undefined): void {
    if (!ready || !userId) return;
    const flag = `analytics_activated_${userId}`;
    try {
        if (localStorage.getItem(flag)) return;
        localStorage.setItem(flag, '1');
    } catch {
        // storage blocked: fall through and send
    }
    track('activated', { source: 'first_clip' });
}
