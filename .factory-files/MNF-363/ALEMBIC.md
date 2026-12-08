# Alembic chain (MNF-363)

## State

- Single chain, single head: `3fc995162fba`. Root: `d1bb6de2e92b`.
- The Neon DB is stamped at `3fc995162fba`. That file was missing from the repo;
  it is restored in `backend/alembic/versions/3fc995162fba_reconcile_schema_with_live_db.py`.
- `alembic upgrade head` works on an empty DB and produces the same schema as the
  live DB (see "Verification").
- `backend/tests/test_alembic_chain.py` is the CI guard (single head, no missing
  parent, live stamp is the head). Offline, no DB.

## Why the chain had gaps

The app began with `SQLModel.metadata.create_all` and ad-hoc `fix_db*.py` scripts, so
some objects exist in the live DB that no migration creates. Two kinds of fix:

1. `d1bb6de2e92b` (root) now also creates `clip.uploadDate` (TEXT), `space` and `note`,
   which later revisions assume (`6f97a37272b1` alters `uploadDate`, `4106d5e2c475`
   adds FKs to `space`). This is a no-op for any DB already past the root, so applied
   history is unchanged.
2. `3fc995162fba` (new head) creates everything else, guarded by inspector checks:
   nine `clip` columns, `spark`, link tables, template tables, `asyncjob` and the
   `director*` family. Its downgrade is intentionally a no-op.

## `director*` tables: legacy, no models

`directorproject`, `directorshot`, `cinematicasset`, `shotassetlink` have no SQLModel
models and no code uses them. They hold real data. Decision: **documented as legacy;
not modelled, never dropped.** They are created by `3fc995162fba` only so a replayed
schema matches the live one. Remove them only with an explicit owner decision and a
backup.

## Verification (2026-12-08)

- Local PostgreSQL 17, empty DB: `alembic upgrade head` ran all 17 revisions.
- Compared against a scratch Neon branch of the clip-saver project (copy of main, since
  deleted): per-table md5 of all columns (type, nullability, default), PK/FK/unique
  constraints and indexes, using `backend/scripts/schema_signature.sql`. All 30 tables
  identical.
- Re-ran with the DB stamped at `4aa773e21e0c` (everything present): upgrade is a clean
  no-op. `pg_dump -s` was not used: the Neon server is PG 18 and only client 17 is
  installed, so the same comparison was done via catalog queries.

To re-check any DB: `psql -f backend/scripts/schema_signature.sql <url>` and diff.

## Follow-up for the dispatcher: production stamp

Production is stamped at `3fc995162fba`, which now exists in the repo as the head, so
**no stamp change is needed**. `alembic upgrade head` on prod is a no-op. Nothing was
run against production. If a prod stamp ever has to be forced (it should not):

```sql
-- ONLY on the owner's explicit OK; run by the owner/dispatcher, not a worker
update alembic_version set version_num = '3fc995162fba';
```
