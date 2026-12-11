# Architecture Decision Records

Load-bearing decisions for the Cloud Provision Portal, recorded 2026-12-11
from the implementation history (stages B1–B14, F1–F10, DOCKER-D). Each ADR
states the context, the decision as built, and its consequences — including
the trade-offs accepted. Status is `Accepted` unless noted.

| ADR | Decision |
|---|---|
| [0001](0001-clean-architecture-layers.md) | Clean-architecture layers with enforced import direction |
| [0002](0002-unit-of-work.md) | Unit of Work: one transaction per write use case |
| [0003](0003-transactional-outbox.md) | Transactional outbox with at-least-once relay |
| [0004](0004-deterministic-enrichment-llm-advisory.md) | Deterministic enrichment first; LLM advisory optional and on-demand |
| [0005](0005-authentication-and-sessions.md) | Argon2id + short-lived access tokens with rotating, revocable refresh tokens |
| [0006](0006-idempotent-ingestion-dedup.md) | Idempotent ingestion via `(tenant, source, external_id)` dedup |
| [0007](0007-provisioning-guardrails-and-money.md) | Provisioning guardrails before writes; money as integer cents |
| [0008](0008-terraform-executor.md) | Stateless, library-backed Terraform execution in scratch workdirs |
| [0009](0009-frontend-token-storage.md) | Browser token storage in localStorage (accepted trade-off) |
| [0010](0010-production-containers.md) | Production containers and single-entrypoint compose topology |
| [0011](0011-reproducible-pinned-stack.md) | Reproducible stack: exact pins, loopback binding, two Redis roles |
