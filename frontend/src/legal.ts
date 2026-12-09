// Shared constants for the landing/legal/support pages (MNF-732).
// Owner: fill the placeholders below before publishing. Nothing here is legal advice.

export const PRODUCT_NAME = 'ClipCoba';

// Taken from the existing Privacy Policy text. Owner: confirm this mailbox exists.
export const SUPPORT_EMAIL = 'support@clipcoba.com';

// Placeholders: do NOT invent these. Owner fills in.
export const LEGAL_ENTITY_NAME = '[Legal entity name: owner to fill]';
export const LEGAL_ADDRESS = '[Registered address: owner to fill]';
export const GOVERNING_LAW = '[Governing law / jurisdiction: owner to fill]';

// Pricing: the ONE place the displayed price lives. Landing, Subscription and Terms pages all read it.
// It must match the Stripe price in backend env STRIPE_PRICE_ID (see docs/ENTITLEMENTS.md, "Displayed price").
export const PRO_PLAN = {
    name: 'Pro',
    price: '$29',
    interval: '/month',
    features: ['Unlimited Clips', 'Viral Tracker Access', 'Advanced Ideation Tools'],
} as const;

export const LEGAL_LAST_UPDATED = 'December 8, 2026';
