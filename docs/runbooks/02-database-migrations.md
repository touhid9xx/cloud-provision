# 02 — Database & migrations

Current head: **`0007_execution`** (`0001_users` → `0002_events` →
`0003_outbox` → `0004_enrichment` → `0005_audit` → `0006_provisioning` →
`0007_execution`). The database URL comes from Settings (`.env`), never from a
hardcoded alembic URL.

## Everyday commands

```bash
alembic -c backend/alembic.ini upgrade head   # apply migrations (dev, host-run)
alembic -c backend/alembic.ini current        # show current revision
alembic -c backend/alembic.ini history        # revision chain
```

Prod compose (one-off, inside the backend container — run once before first
`up`, and after any migration-adding deploy):

```bash
docker compose -f docker-compose.prod.yml run --rm backend alembic -c backend/alembic.ini upgrade head
```

Verify the prod database landed at head:

```bash
docker compose -f docker-compose.prod.yml run --rm backend alembic -c backend/alembic.ini current
# → 0007_execution (head)
```

## Backup (logical)

```bash
# dev compose
docker compose exec postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > backup-$(date +%F).sql
# restore into an empty database
docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < backup-YYYY-MM-DD.sql
```

## Fresh reset — LOCAL DEVELOPMENT ONLY

`downgrade base` drops **all** tables (users, events, audit log, requests).
Use only on throwaway local databases (e.g. to re-run the first-account-admin
bootstrap or reproduce a clean install):

```bash
alembic -c backend/alembic.ini downgrade base
alembic -c backend/alembic.ini upgrade head
# restart backend + worker afterwards
```

Never run this against a database whose audit log matters.

## Notes

- On Windows, `backend/alembic/env.py` selects the Selector event loop — same
  psycopg/Proactor workaround as `python -m backend`; don't remove it.
- Floci resources are **not** in Postgres: resetting the DB does not delete
  emulator buckets/VPCs. Clean those in the Floci console (runbook 04).
- Migration roundtrip (downgrade base + upgrade head + current) is part of the
  stage-gate verification pattern; run it on a scratch database, not data you
  care about.
