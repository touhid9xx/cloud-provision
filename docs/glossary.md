# Glossary

| Term | Meaning in this system |
|---|---|
| **Advisory (LLM)** | Optional, on-demand LLM suggestion attached to an enrichment. Adapters: OpenCode / Fake / Disabled. Never in the pipeline's critical path (ADR-0004). |
| **Audit log** | Append-only record of triage, escalation, approval, execution, and account changes (`audit_log` table; admin-only UI). |
| **Composition root** | The only module allowed to wire infrastructure adapters into the application (`backend/composition/`; ADR-0001). |
| **Dead letter (DLQ)** | An outbox message that exhausted its retry budget, marked `dead` and copied to the `outbox.dlq` topic. The DB row is the durable record (runbook 03). |
| **Dedup key** | `(tenant_id, source, external_id)` — resubmitting it returns the stored event; first write wins (ADR-0006). |
| **Enrichment** | Deterministic risk scoring of an event payload (`payload-signals/v1`): weighted signals → score 0–100 with contributing signals recorded. Score ≥ 40 derives a finding. |
| **Finding** | A "warrants a human" derivative of enrichment. Severity = max(reported, score-derived). Lifecycle `open → acknowledged → closed`. |
| **Floci** | The local AWS emulator (the only one used). Execution target by default — real Terraform semantics, $0 spend. |
| **Guardrail** | A pre-write check: module allowlist, monthly cost cap, role requirements (ADR-0007). |
| **Head** | Latest Alembic migration (`0007_execution` at time of writing). Check with `alembic … current`. |
| **Outbox** | Pattern where a domain row and an intended-publication row commit in one transaction; a relay publishes afterwards, at-least-once (ADR-0003). |
| **Refresh lineage** | The single current refresh-token ID per user (`users.refresh_jti`). Rotation invalidates the predecessor; replaying one → `401 token_revoked` (ADR-0005). |
| **Request ID** | Correlation ID preserved from `X-Request-ID` or generated; on every response and log line. |
| **Scratch workdir** | Per-execution temporary Terraform directory, deleted after the run. Stateless by design (ADR-0008). |
| **Signal** | One weighted enrichment rule hit (e.g. MFA absent) contributing to the risk score, recorded with the enrichment. |
| **Triaged (event)** | Event status after its finding's first triage action: `received → enriched → triaged`. |
| **Unit of Work (UoW)** | Transaction boundary object: one per write use case, one commit; owns the session so repositories never commit (ADR-0002). |
