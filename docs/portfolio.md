# Portfolio write-up — Cloud Provision Portal

**Secure event-driven observability accelerator + self-service cloud
provisioning portal.** Security events stream in over HTTP and Kafka, are
deduplicated and risk-scored, become findings a human triages, and drive an
approval workflow that provisions AWS resources through Terraform — with every
step audit-logged and every surface observable.

> Evaluate in 10 minutes: follow the README quick start, then walk
> [`docs/demo.md`](demo.md) Acts 1–5. A screenshot-rich end-user guide (PDF)
> is generated from the running system in the project root.

## Why this exists

Three workflows that usually live in three disconnected tools — *getting cloud
resources*, *making sense of security events*, and *proving what happened
afterwards* — are one loop here:

```
event arrives → dedup → enrich & score → finding → triage/escalate
                                                    ↓
request → cost guardrails → approve → Terraform execute → audit + metrics
```

The design goal was rehearsal fidelity: the full production-shaped loop
(request, approve, execute, audit) runs end-to-end against a local AWS
emulator (Floci) for **$0**, so the workflow can be demonstrated, tested, and
broken safely before it ever touches a real account.

## What was built

**Event pipeline (B3–B6).** HTTP and Kafka ingestion sharing one use case;
idempotent dedup on `(tenant, source, external_id)`; a transactional outbox
(at-least-once relay, backoff retries, dead-lettering to `outbox.dlq`);
deterministic payload-signal scoring that derives findings at score ≥ 40;
forward-only triage lifecycle and an append-only audit log.

**Provisioning (B7–B8, B11).** Intake enforces an approved-module allowlist
and a monthly cost cap *before* anything is stored (money is integer cents in
domain and DB). Admins approve; a stateless executor renders a root module from
the Terraform library (`s3, vpc, eks, msk, elasticache, iam, kms`), runs
`init → plan → apply` in a scratch workdir, and records `executed`/`failed`
with output — S3/VPC/IAM/KMS execute for real against Floci.

**Portal (F1–F10).** Next.js 16 / React 19 / Tailwind v4 / shadcn-ui:
role-aware shell, Google-style server-side search, findings & escalations UI,
provisioning with service-selection chips and tooltips, execution states,
admin account management, an on-demand advisory-LLM widget, and a public
surface (animated landing page with Framer Motion, contact, GDPR privacy +
consent).

**Platform (B9–B14, DOCKER-D).** Optional advisory LLM (OpenCode/Fake/Disabled
adapters, never blocking), Prometheus scrape + alert rules, provisioned Grafana
dashboard, opt-in OpenTelemetry tracing to Jaeger, a Helm chart with optional
Ingress, hardened dependencies (pip-audit clean), security-headers/body-limit
middleware — and production Docker images (Terraform baked into a 585 MB
backend; 295 MB standalone frontend) behind a single-entrypoint nginx compose.

## Architecture decisions (the short list)

Full records with alternatives and consequences: [`docs/adr/`](adr/README.md).

- **0001 Clean layers** — domain/application/infrastructure/interfaces/
  composition with test-enforced import rules; composition is the only wiring point.
- **0002 Unit of Work** — one UoW, one commit per write use case; repositories
  never commit or open sessions.
- **0003 Transactional outbox** — no direct Kafka writes from use cases;
  at-least-once relay + idempotent consumers kill the dual-write problem.
- **0004 Deterministic before LLM** — rules score first; the LLM advises on
  demand and can be disabled entirely without pipeline impact.
- **0005 Auth** — Argon2id, 15-minute access tokens, rotating refresh tokens
  with replay detection and instant revocation; first account bootstraps admin.
- **0006–0007 Safety rails** — idempotent ingestion; allowlist + cost cap
  before writes; integer-cents money.
- **0008 Stateless execution** — per-request scratch workdirs, no state files
  to corrupt or lock; failures recorded, never bare 500s.
- **0009–0011 Trade-offs on the record** — localStorage tokens (accepted,
  with a documented BFF upgrade path), single-entrypoint container topology,
  exact version pinning everywhere.

## How it was built (process as evidence)

The system was delivered in ~25 gated stages (B1–B14 backend, F1–F10 frontend,
SEO+nginx, DOCKER-D containers, DOC0–DOC5 docs), each committed only after a
verification pass: static gates (ruff, mypy strict, bandit, pip-audit, ESLint,
typecheck, actionlint), 338 backend tests (CI enforces ≥85% coverage;
architecture tests police the layering), and live smoke scripts that exercise
the real pipeline — including real Terraform applies.

The smokes earned their keep. Bugs caught by running the system, not by
reading it: an executed request mislabeled "Rejected" in the UI; a consent
banner violating a React hooks rule; a loopback-bound API returning 502 behind
nginx; S3 virtual-host URLs (`<bucket>.floci`) failing DNS with hostname
endpoints; a 60s proxy timeout killing synchronous Terraform runs. Each fix is
in git history with its test or smoke proof (ADRs 0008/0010, stage commits).

## Stack

| Layer | Choice (pinned) |
|---|---|
| Backend | Python 3.12, FastAPI 0.167, Pydantic 2.14, SQLAlchemy 2.0 async + psycopg 3, Alembic, aiokafka, redis-py, slowapi, PyJWT, argon2-cffi, structlog, prometheus-fastapi-instrumentator, OpenTelemetry |
| Frontend | Next.js 16.5.1, React 19.3.1, TypeScript 5.9.3, Tailwind CSS 4.3.5, shadcn/ui (Radix), Framer Motion 15 |
| Infrastructure | Terraform 1.17.3 (module library), Helm 4.3.3 chart, Docker (compose dev + prod), nginx |
| Data & bus | PostgreSQL 16, Redis 7.4 (broker + cache), Redpanda (Kafka API) |
| Emulation & observability | Floci (local AWS emulator), Prometheus, Grafana, Jaeger |

## Skills this demonstrates

Clean architecture & hexagonal-style boundaries · Unit of Work / repository
pattern · transactional outbox & Kafka consumers · idempotent producer/consumer
design · RBAC + JWT rotation/revocation · Terraform module libraries & execution
harnesses · Docker multi-stage builds & compose topology · Helm packaging ·
Prometheus/Grafana/OpenTelemetry · Next.js App Router (incl. standalone output)
· server-side search & pagination contracts · CI/CD quality gates (lint,
strict typing, coverage, SAST, dependency audit, IaC fmt/validate, chart and
image builds) · technical writing (ADRs, runbooks, demo script, user guide).

## Honest limitations (and what's next)

- **No destroy lifecycle** — execution creates; teardown is an operator action
  in the emulator/account (documented in runbooks, ADR-0008).
- **Cost cap is a per-request intake guardrail**, not an aggregate billing
  ledger — cloud-side budgets remain the backstop.
- **EKS/MSK/ElastiCache modules validate but don't execute** against the
  emulator yet; S3/VPC/IAM/KMS do (executor honesty table in
  `infrastructure/terraform/modules/README.md`).
- **localStorage tokens** are an accepted trade-off for a local-first portal;
  the httpOnly-cookie BFF migration path is specified in ADR-0009.
- Single-node deployment shape (compose/Helm app tier is stateless, but the
  exercise deliberately avoids multi-region concerns).

## Further reading

- [README](../README.md) — quick starts, ports, gates.
- [ADRs](adr/README.md) · [Runbooks](runbooks/README.md) · [Demo script](demo.md)
- [API reference](api.md) · [Glossary](glossary.md)
- `infrastructure/terraform/modules/README.md` — module inventory and
  executor-support honesty table.
