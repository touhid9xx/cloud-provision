# 0006 — Idempotent ingestion via `(tenant, source, external_id)` dedup

- **Status:** Accepted
- **Date:** 2026-12-11 (recorded; implemented in B3)

## Context

Events arrive over two channels (HTTP POST and Kafka) with retries at every
layer, and the outbox relay delivers at-least-once (ADR-0003). Without
idempotency, every retry risks duplicate events, duplicate enrichments, and
duplicate findings.

## Decision

- The dedup key is `(tenant_id, source, external_id)`, enforced by a database
  unique constraint.
- Re-submitting an existing key returns the stored event unchanged — no second
  row, no second outbox message, no second enrichment. First write wins.
- Kafka and HTTP producers share the same ingest use case, so the guarantee
  holds identically on both channels.
- Downstream consumers additionally dedup on the event ID, closing the loop
  for redelivered outbox messages.

## Consequences

- Producers must supply stable external IDs (they are part of the contract,
  documented in the ingest API).
- A reused external ID with a *different* payload is silently treated as the
  original event — acceptable here because external IDs are producer-scoped
  and unique by construction, but it must be understood by integrators.
- Safe retries everywhere: clients and the relay can retry aggressively.
