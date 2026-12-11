# API reference

Base paths: everything under `/api/v1`, **except** the health router, which is
mounted at the root *and* under `/api/v1` (`/healthz`, `/readyz`,
`/health/{component}` work both ways). Interactive docs: `/docs`, schema:
`/openapi.json`. Auth: `Authorization: Bearer <access_token>` where marked.
Errors always use the envelope `{"error":{"code","message","request_id","details?"}}`.

Auth legend: **public** · **user** (any authenticated role) ·
**operator+** (admin or operator) · **admin**.

## Health (public)

| Method | Path | Notes |
|---|---|---|
| GET | `/healthz` | Liveness only, no I/O |
| GET | `/readyz` | db/redis/kafka required (503 if any fails); llm/outbox/floci informational |
| GET | `/health/{component}` | One probe: `db`, `redis`, `kafka`, `llm`, `outbox`, `floci` |

## Auth

| Method | Path | Auth | Notes |
|---|---|---|---|
| POST | `/api/v1/auth/register` | public | First account on a fresh DB becomes admin |
| POST | `/api/v1/auth/login` | public | Rate-limited (5/min/address); uniform failure (no enumeration) |
| POST | `/api/v1/auth/refresh` | refresh token | Rotates; replay → `401 token_revoked` |
| POST | `/api/v1/auth/logout` | user | Revokes the refresh lineage |
| GET | `/api/v1/auth/me` | user | Current account |
| GET | `/api/v1/auth/users` | admin | Account list |
| POST | `/api/v1/auth/users/{user_id}/role` | admin | Self-role changes refused |
| POST | `/api/v1/auth/users/{user_id}/disable` | admin | Kills refresh token; self-disable refused |
| POST | `/api/v1/auth/users/{user_id}/activate` | admin | Old sessions are not resurrected |

## Events & enrichment

| Method | Path | Auth | Notes |
|---|---|---|---|
| POST | `/api/v1/events` | operator+ | Idempotent on `(source, external_id)` per tenant (ADR-0006) |
| GET | `/api/v1/events` | user | Filters: `q`, `severity`, `source`; paged |
| GET | `/api/v1/events/{event_id}` | user | Event + payload |
| GET | `/api/v1/events/{event_id}/enrichment` | user | Enrichment, signals, derived finding |
| POST | `/api/v1/events/{event_id}/enrich` | operator+ | Manual enrichment (same use case as the consumer) |
| POST | `/api/v1/events/{event_id}/advisory` | user | Optional LLM advice; `503` when adapter disabled (ADR-0004) |

## Findings, escalations, audit

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/api/v1/findings` | user | Filters: `q`, `status`; paged |
| GET | `/api/v1/findings/{finding_id}` | user | Finding + enrichment + escalations |
| POST | `/api/v1/findings/{finding_id}/triage` | operator+ | Forward-only: open → acknowledged → closed |
| POST | `/api/v1/findings/{finding_id}/escalate` | operator+ | Reason required |
| GET | `/api/v1/escalations` | user | List (filter `status`) |
| GET | `/api/v1/escalations/{escalation_id}` | user | One escalation |
| POST | `/api/v1/escalations/{escalation_id}/status` | operator+ | Acknowledge/close |
| GET | `/api/v1/audit` | admin | Append-only audit entries, newest first |

## Provisioning

| Method | Path | Auth | Notes |
|---|---|---|---|
| POST | `/api/v1/provisioning/requests` | user | Allowlist + cost-cap checked before storage (ADR-0007) |
| GET | `/api/v1/provisioning/requests` | user | Filter `status`, search `q`; paged |
| GET | `/api/v1/provisioning/requests/{request_id}` | user | Includes execution output / `failure_reason` |
| POST | `/api/v1/provisioning/requests/{request_id}/decide` | admin | `approved` / `rejected` |
| POST | `/api/v1/provisioning/requests/{request_id}/execute` | admin | Synchronous Terraform run; minutes, not seconds (ADR-0008) |

## Cross-cutting behaviour

- **Request IDs** — valid incoming `X-Request-ID` preserved, else generated;
  stamped on every response and bound into logs.
- **Validation** — invalid filters/enums → `422` with code `invalid_request`;
  oversized bodies → `413 payload_too_large`; security headers on all responses.
- **Money** — requests carry `estimated_monthly_cost_dollars` at the edge;
  storage is integer cents (`estimated_monthly_cost_cents`).
- **Kafka topics** — consumers read `security.events.raw`
  (`KAFKA_EVENTS_TOPIC`); the relay publishes `security.events.received`
  (`KAFKA_RECEIVED_TOPIC`); dead letters go to `outbox.dlq` (`OUTBOX_DLQ_TOPIC`).
