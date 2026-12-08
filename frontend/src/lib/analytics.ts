import posthog from 'posthog-js';

// Funnel analytics (see docs/ANALYTICS.md). No-op unless VITE_POSTHOG_KEY is set.
// Properties must never contain PII: only opaque ids, plan/price ids, pack ids, source.
export type FunnelEvent = 'signup' | 'paywall_view' | 'checkout_start' | 'activated';
export type EventProps = { plan?: string; price_id?: string; pack?: string; source?: string };

const KEY = import.meta.env.VITE_POSTHOG_KEY as string | undefined;
const HOST = (import.meta.env.VITE_POSTHOG_HOST as string | undefined) || 'https://us.i.posthog.com';

let ready = false;

export const analyticsEnabled = () => Boolean(KEY);

export function initAnalytics(): void {
    if (!KEY || ready) return;
    try {
        posthog.init(KEY, {
            api_host: HOST,
            autocapture: false,
            capture_pageview: false,
            disable_session_recording: true,
            person_profiles: 'identified_only',
            sanitize_properties: (props) => {
                for (const k of ['$current_url', '$referrer']) {
                    if (typeof props[k] === 'string') props[k] = props[k].split('?')[0];
                }
                return props;
            },
        });
        ready = true;
    } catch {
        // analytics must never break the app
    }
}

export function identify(userId: string): void {
    try {
        if (ready && userId) posthog.identify(String(userId));
    } catch {
        // ignore
    }
}

export function resetAnalytics(): void {
    try {
        if (ready) posthog.reset();
    } catch {
        // ignore
    }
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
