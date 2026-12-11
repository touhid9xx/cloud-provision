# Operations runbooks

Symptom-driven procedures for running, diagnosing, and recovering the Cloud
Provision Portal. Commands are given for bash with PowerShell equivalents where
the platform matters (the development machine is Windows + Docker Desktop).

| Runbook | Use when |
|---|---|
| [01 — Local development](01-local-development.md) | Starting/stopping either mode; port conflicts; Python-version and CORS traps; stale processes |
| [02 — Database & migrations](02-database-migrations.md) | Schema changes; verifying head (`0007_execution`); backup; the destructive fresh-reset |
| [03 — Event pipeline](03-event-pipeline.md) | Events stuck in `received`; no enrichment/finding; outbox backlog or dead letters |
| [04 — Provisioning execution](04-provisioning-execution.md) | Terraform execution `failed`; cost-cap refusals; cleaning up emulator resources (no destroy lifecycle yet) |
| [05 — Authentication & accounts](05-authentication-admin.md) | Locked-out admins; `token_revoked`; disabled accounts; login rate limiting |
| [06 — Observability](06-observability.md) | Grafana/Prometheus/Jaeger checks; empty dashboards; enabling traces |
| [07 — Configuration & secrets](07-configuration-secrets.md) | `.env` generation; rotating `JWT_SECRET_KEY` / `ENCRYPTION_KEY` / Grafana password; LLM adapter startup refusal |

Golden rules:

1. **Read `/readyz` first** — `components:{db,redis,kafka}` gate readiness;
   `llm`, `outbox`, `floci` are informational.
2. **Logs are JSON lines** with `event`, `logger`, `request_id` — grep the
   `event` field, don't eyeball prose.
3. **Destructive resets are local-only procedures.** Production data recovery
   goes through backups (runbook 02), never `downgrade base`.
