# MNF-664 production redeploy

- master = dev content via merge commit 340d241 (fast-forward push, no force). Only master-only file dropped: `create_tester.sh` (removed on dev in MNF-366).
- Coolify prod backend: SECRET_KEY (new, 64 hex), REPLICATE_WEBHOOK_SIGNING_SECRET (generated placeholder, see below), DATABASE_URL (Neon, from Bitwarden). Bitwarden keys: CLIP_SAVER_PRODUCTION_SECRET_KEY, CLIP_SAVER_PRODUCTION_REPLICATE_WEBHOOK_SIGNING_SECRET.
- Alembic not run: dev adds no migrations vs master; prod DB (Neon) has 9 owner/test users, 51 clips, kept untouched. Its alembic_version row is a revision not in the repo (pre-existing gap).

## Pending
- Replicate: real `whsec_` from Replicate account not fetched (token only in Coolify). Until set, /api/webhooks/replicate rejects.
- Stripe test webhook (checkout.session.completed, async_payment_succeeded): no Stripe test key in Bitwarden (MNF-659).
- gitleaks findings: not verifiable by me whether rotated. JWT key: rotated (new prod SECRET_KEY now live). Old DB URL: prod now on Neon, old DB not checked. Owner-only, one line: rotate the Google/YouTube API key (in `server/.env` history) and the ScrapeCreators key at the providers, and delete the old pre-Neon database; the 6 other hits are YouTube player JS (false positives).
