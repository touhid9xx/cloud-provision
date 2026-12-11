# 0003 — Transactional outbox with at-least-once relay

- **Status:** Accepted
- **Date:** 2026-12-11 (recorded; implemented in B4)

## Context

Use cases must publish domain events (e.g. `security.events.received`) without
calling Kafka directly. Publishing before commit risks phantom events on
rollback; publishing after commit risks losing events on a crash in between —
the classic dual-write problem.

## Decision

- The use case writes the domain row **and** an `outbox_messages` row in the
  same transaction (ADR-0002).
- A relay in the worker publishes pending outbox rows to Kafka after commit:
  **at-least-once** delivery, retry with backoff, dead-lettering once the
  attempt budget is exhausted.
- Consumers are idempotent (ADR-0006): redelivery of the same event ID is a
  no-op, which is what makes at-least-once safe.

## Consequences

- "Stored" reliably implies "will be published"; ordering per aggregate is
  preserved by the single relay.
- Delivery is eventually consistent — consumers must tolerate duplicates and
  delay, and the outbox table needs retention/dead-letter operations attention.
- `/readyz` reports outbox backlog informationally so a stuck relay is visible
  without failing readiness.

## Alternatives considered

- **Direct publish in the use case** — rejected: dual-write data loss/phantoms.
- **XA/2PC across Postgres and Kafka** — rejected: not practically supported
  by Kafka; operational complexity far beyond the benefit here.
- **CDC from the WAL** — rejected for now: heavier infrastructure (Debezium
  connectors) than a relay loop in the existing worker.
