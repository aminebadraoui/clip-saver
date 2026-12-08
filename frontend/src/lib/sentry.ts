import * as Sentry from '@sentry/react';

// Error reporting. No-op unless VITE_SENTRY_DSN is set. No PII is sent.
const DSN = import.meta.env.VITE_SENTRY_DSN as string | undefined;

export const sentryEnabled = () => Boolean(DSN);

export function initSentry(): void {
    if (!DSN) return;
    try {
        Sentry.init({
            dsn: DSN,
            environment: (import.meta.env.VITE_APP_ENV as string | undefined) || import.meta.env.MODE,
            // No PII: the browser SDK sends none by default; do not add user/IP data here.
            tracesSampleRate: 0,
        });
    } catch {
        // reporting must never break the app
    }
}

export { Sentry };
