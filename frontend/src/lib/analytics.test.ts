import { beforeEach, describe, expect, it, vi } from 'vitest';

const posthog = vi.hoisted(() => ({
    init: vi.fn(), register: vi.fn(), reset: vi.fn(), capture: vi.fn(), identify: vi.fn(),
}));
vi.mock('posthog-js', () => ({ default: posthog }));

describe('analytics app name', () => {
    beforeEach(() => {
        vi.resetModules();
        vi.clearAllMocks();
        vi.stubEnv('VITE_POSTHOG_KEY', 'phc_test');
    });

    it('registers app on init, before any event', async () => {
        const { initAnalytics, track } = await import('./analytics');
        initAnalytics();
        track('signup');
        expect(posthog.register).toHaveBeenCalledWith({ app: 'clip-saver' });
        expect(posthog.register.mock.invocationCallOrder[0])
            .toBeLessThan(posthog.capture.mock.invocationCallOrder[0]);
    });

    it('registers app again after logout reset', async () => {
        const { initAnalytics, resetAnalytics } = await import('./analytics');
        initAnalytics();
        posthog.register.mockClear();
        resetAnalytics();
        expect(posthog.register).toHaveBeenCalledWith({ app: 'clip-saver' });
        expect(posthog.register.mock.invocationCallOrder[0])
            .toBeGreaterThan(posthog.reset.mock.invocationCallOrder[0]);
    });

    it('sends funnel events only: no replay or heatmaps', async () => {
        const { initAnalytics } = await import('./analytics');
        initAnalytics();
        expect(posthog.init.mock.calls[0][1]).toMatchObject({
            autocapture: false,
            disable_session_recording: true,
            enable_heatmaps: false,
            capture_dead_clicks: false,
            capture_performance: { web_vitals: false, network_timing: false },
        });
    });
});
