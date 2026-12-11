# 03 — Event pipeline: stuck events, missing enrichment, dead letters

Pipeline: ingest (HTTP/Kafka) → stored + outbox row → relay publishes
`security.events.received` → enrichment consumer scores → finding if ≥ 40.

## First checks (in order)

```bash
curl http://127.0.0.1:8000/readyz          # db/redis/kafka must be true
curl http://127.0.0.1:8000/health/outbox   # "N pending, M dead-lettered"
```

- Is the **worker** running? (`python -m backend.worker`) Relay and enrichment
  both live there; without it events sit in `received` forever.
- Is **Redpanda** healthy? `docker compose ps` (dev) — kafka component in
  `/readyz` false means the broker is down or unreachable from the worker.

## Symptom: event exists, no enrichment after a minute

1. Worker running? (above)
2. Outbox backlog? `GET /health/outbox` — pending counts growing means the
   relay cannot publish (broker down) or the worker is stopped.
3. Manual nudge: admins/operators can press **Enrich now** on the event detail
   page (or `GET /api/v1/events/{id}/enrichment` to inspect state). Manual
   enrichment uses the same use case as the consumer.
4. No finding is **not** a fault by itself: findings derive only at score ≥ 40.
   A low-signal payload (e.g. plain health check) correctly stays finding-free.

## Symptom: dead letters appear (`outbox.dlq`)

Mechanics: the relay retries with exponential backoff
(`min(2^attempts, cap)` seconds) up to `OUTBOX_MAX_ATTEMPTS` (default **10**),
then marks the row `dead` in `outbox_messages` and best-effort copies it to the
Kafka topic **`outbox.dlq`** (`OUTBOX_DLQ_TOPIC`). The dead DB row is the
durable record; the DLQ copy is best-effort.

Diagnose:

```sql
select topic, attempts, last_error, created_at
from outbox_messages
where status = 'dead'
order by created_at desc
limit 20;
```

- `last_error` usually names the cause (broker unreachable, topic missing,
  serialization). Fix the cause first — the dead row will not self-heal.
- Dead rows are terminal by design: after fixing the cause, **republish**
  deliberately (re-drive the business record, e.g. re-ingest/re-enrich via the
  API), then clean the dead rows. Do not flip `status` back to `pending`
  blindly — duplicate delivery is safe (consumers dedup, ADR-0006), but a
  permanently poisoned payload will just dead-letter again.
- Prevention: alert on outbox pending count/age (the `/health/outbox` probe
  and `outbox` component in `/readyz` are informational by design so a wedged
  relay without failing readiness — wire your alert to the probe).
