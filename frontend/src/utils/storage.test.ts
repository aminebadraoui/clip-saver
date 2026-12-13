import { describe, expect, it, vi } from 'vitest';

vi.mock('@/lib/analytics', () => ({ trackActivatedOnce: vi.fn() }));
vi.mock('@/config', () => ({ API_URL: 'https://api-dev.clipcoba.com' }));

describe('storage API host', () => {
    it('uses the configured API on any clipcoba.com host, never a hardcoded one', async () => {
        const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => [] });
        vi.stubGlobal('fetch', fetch);
        vi.stubGlobal('window', { location: { hostname: 'dev.clipcoba.com' } });
        vi.stubGlobal('localStorage', { getItem: () => null });
        const { getClips } = await import('./storage');
        await getClips();
        expect(fetch.mock.calls[0][0]).toBe('https://api-dev.clipcoba.com/api/clips');
    });
});
