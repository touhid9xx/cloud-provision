# Cloud Provision Portal

**A secure, event-driven observability accelerator with a self-service cloud
provisioning portal.** Security events arrive over HTTP or Kafka, are
deduplicated, enriched and scored, and become findings a human triages.
Engineers then request AWS resources through an approval workflow with cost
guardrails; Terraform executes approved requests against a local AWS emulator
(Floci), and every step — triage, escalation, approval, execution, account
change — lands in an append-only audit log.

![Theme](https://img.shields.io/badge/theme-Kashmiri%20Apple%20Red-B01E28) ![Stack](https://img.shields.io/badge/backend-FastAPI%20%C2%B7%20Python%203.12-33679E) ![Frontend](https://img.shields.io/badge/frontend-Next.js%2016%20%C2%B7%20React%2019-8A7471)

## Highlights

- **Event pipeline** — HTTP + Kafka ingestion with `(tenant, source, external_id)`
  deduplication, a transactional outbox relay (at-least-once publish after
  commit, backoff retries, dead-lettering), and deterministic enrichment that
  scores payload risk signals (`payload-signals/v1`); score ≥ 40 derives a finding.
- **Triage & escalation** — forward-only finding lifecycle
  (`open → acknowledged → closed`), reason-required escalations, and a full
  audit trail of every transition.
- **Guardrailed provisioning** — intake enforces an approved-module allowlist
  and a monthly cost cap *before* anything is stored; admins approve, then a
  Terraform executor renders a root module from the module library
  (`infrastructure/terraform/modules/`) and applies it — S3/VPC/IAM/KMS execute
  for real against Floci today. Money is integer cents everywhere in domain/DB.
- **Optional advisory LLM** — on-demand second opinion per enrichment
  (OpenCode/Fake/Disabled adapters); never in the critical path.
- **Security-first defaults** — Argon2id passwords, rotating refresh tokens
  with replay detection, login rate limiting, uniform error envelope, security
  headers + body-size limit middleware, role-based access (admin/operator/viewer),
  first registered account bootstraps as admin.
- **Fully observable** — structured JSON logs with redaction, Prometheus metrics
  + alert rules, a provisioned Grafana dashboard, opt-in OpenTelemetry tracing
  to Jaeger, and liveness/readiness/informational health probes.
- **Production-shaped delivery** — multi-stage Docker images (Terraform baked
  into the backend), a production compose topology behind nginx, and a Helm
  chart for Kubernetes.

## Architecture

Clean-architecture layering with enforced import rules (architecture tests):

```
domain         pure Python — entities, value objects, rules
  ↑
application    use cases + Protocol ports (no framework/SDK imports)
  ↑
infrastructure adapters: SQLAlchemy UoW, Kafka, Redis, Terraform executor, LLM
  ↑
interfaces     FastAPI routes/schemas/middleware
  ↑
composition    the only place concrete adapters are wired together
core           config, logging, crypto (imports no layer)
```

Cross-cutting rules:

- **Unit of Work** — one UoW and one commit per write use case; repositories
  never commit or open sessions.
- **Outbox** — domain rows and an outbox row commit together; the relay
  publishes afterwards, so "stored" always implies "will be published".
- **Idempotency** — event dedup key and consumer-side dedup make at-least-once
  delivery safe.

```mermaid
flowchart LR
    subgraph producers["Producers"]
        HTTP["HTTP ingest<br/>POST /api/v1/events"]
        KafkaIn["Kafka<br/>security.events.raw"]
    end
    subgraph core["Portal core"]
        W["Worker: outbox relay"]
        E["Enrichment<br/>risk scoring"]
        F["Findings → triage<br/>→ escalations"]
        P["Provisioning<br/>allowlist + cost cap → approve"]
    end
    subgraph exec["Execution"]
        T["Terraform executor"]
        Floci["Floci (local AWS emulator)"]
    end
    HTTP --> core
    KafkaIn --> W
    core --> W
    W --> E --> F
    F --> P --> T --> Floci
    core -.->|"audit log (append-only)"| DB[("Postgres")]
    core -.-> Obs["Prometheus · Grafana<br/>Jaeger · JSON logs"]
```

## Repository layout

```
backend/                 FastAPI app + worker (Python 3.12)
  domain/ application/ infrastructure/ interfaces/ composition/ core/
  alembic/               migrations (0001_users … 0007_execution)
  tests/                 unit / integration / architecture / e2e
frontend/                Next.js 16 portal (App Router, Tailwind v4, shadcn/ui)
infrastructure/
  terraform/             module library (s3, vpc, eks, msk, elasticache, iam, kms)
                         + environments/dev
  helm/portal/           Helm chart (backend + frontend, optional Ingress)
  nginx/                 dev proxy (host apps) + prod proxy (service DNS)
  observability/         Prometheus config/alerts, Grafana provisioning/dashboard
docker-compose.yml       local dependency stack (9 services, loopback only)
docker-compose.prod.yml  production-style containerised deployment
.github/workflows/ci.yml Lint · Test · Frontend · Terraform · Helm · Docker · Actionlint
```

## Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Docker Desktop (WSL2 on Windows) | current | runs all infrastructure services |
| Python | **3.12.x** (`>=3.12,<3.13`) | `py -3.12` on Windows; a 3.14 `python` will refuse the install |
| Node.js + pnpm | Node 24, pnpm 12.8.1 (pinned via `packageManager`) | frontend |
| Terraform | 1.17.3 (pinned) | only needed for host-run executions (the backend Docker image bundles it) |
| Helm | 4.3.3 (pinned) | only for chart work |

## Quick start (local development)

Everything except the app processes runs in Docker; the backend and frontend
run natively so you get fast reloads. Every host port is bound to loopback.

```bash
cp .env.example .env

python -m venv .venv                      # Python 3.12
pip install -e "backend[dev]"

# generate the two secrets (one-liners; never commit .env)
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
python -c "import secrets; print(secrets.token_hex(32))"
# → paste into ENCRYPTION_KEY= / JWT_SECRET_KEY=

docker compose up -d                      # postgres, redis×2, redpanda, floci,
                                          # prometheus, grafana, jaeger, nginx

alembic -c backend/alembic.ini upgrade head
python -m backend                         # API → http://127.0.0.1:8000
```

In a second terminal (Kafka ingestion, outbox relay, enrichment):

```bash
python -m backend.worker
```

In a third terminal (Windows PowerShell: same `pnpm` commands):

```bash
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend dev                   # portal → http://localhost:3000
```

Open <http://localhost:3000>. **The first registered account becomes the admin**
(nothing else could mint one); later registrations are viewers. An admin
promotes accounts under **Accounts**. The whole system is also reachable through
the single-origin nginx proxy at <http://127.0.0.1:8080>.

> Windows note: PowerShell 7 + `Invoke-RestMethod` work well against the API;
> browse the portal at `http://localhost:3000` (the backend's one allowed CORS
> origin) for direct API calls.

### Production-style containers (Docker)

```bash
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml run --rm backend alembic -c backend/alembic.ini upgrade head  # first run
docker compose -f docker-compose.prod.yml up -d
# + --profile observability  → Prometheus / Grafana / Jaeger join the stack
```

One public entry point (nginx on `127.0.0.1:${NGINX_PORT:-8080}`); data services
publish no host ports. Images are `cloud-provision/backend:prod` and
`cloud-provision/frontend:prod` (retag/push to `ghcr.io/cloud-provision/*` for
the Helm chart defaults).

### Kubernetes (Helm)

```bash
helm lint infrastructure/helm/portal
helm template portal infrastructure/helm/portal            # + --set ingress.enabled=true
helm upgrade --install portal infrastructure/helm/portal   # secrets via envFrom existing Secret
```

## Services & ports (dev compose, all loopback)

| Port | Service |
|---|---|
| 3000 / 8000 | Frontend (Next.js, host-run) / Backend API (FastAPI, host-run) |
| 8080 | nginx single-origin proxy (`/api`, health, metrics, docs → backend; pages → frontend) |
| 5432 · 6379 · 6380 | Postgres · Redis broker/results (db 1, noeviction) · Redis cache (db 0, allkeys-lru) |
| 9092 | Redpanda (Kafka API) |
| 4566 | Floci AWS emulator |
| 9090 · 3001 · 16686 · 4317/4318 | Prometheus · Grafana · Jaeger UI · OTLP collectors |

Health semantics: `/healthz` is liveness only (no I/O); `/readyz` requires
db/redis/kafka (503 otherwise) and reports llm/outbox/floci informationally.
Metrics at `/metrics`; API docs at `/docs` (OpenAPI at `/openapi.json`).

## Lifecycles

| Entity | Lifecycle |
|---|---|
| Event | `received → enriched → triaged` |
| Finding | `open → acknowledged → closed` (forward-only; closed is terminal) |
| Escalation | `open → acknowledged → closed` (+ `resolved_at`) |
| Provisioning request | `pending_approval → approved/rejected → executing → executed \| failed` |

## Configuration

Copy `.env.example` to `.env`; both compose files and the backend read it.
Key knobs beyond the example: `PROVISIONING_MONTHLY_COST_CAP` (default **$500**),
`PROVISIONING_APPROVED_MODULES` (default `vpc,eks,msk,elasticache,iam,kms,s3`),
`RETENTION_EVENTS_DAYS` (**365**) / `RETENTION_AUDIT_DAYS` (**730**),
`LLM_ADAPTER` (`opencode|fake|disabled`, default `disabled`),
`LLM_MODEL`, `OTEL_TRACING_ENABLED`, `NEXT_PUBLIC_API_BASE_URL` (browser API
origin; empty in the prod image = same-origin through nginx),
`NEXT_PUBLIC_SITE_URL` (canonical URL for SEO metadata).

## Development gates

```bash
# backend (338 tests)
ruff check backend && ruff format --check backend
mypy backend                                   # strict
pytest backend --cov=backend --cov-fail-under=85   # architecture tests enforce layering
bandit -q -r backend -c pyproject.toml
pip-audit                                      # CI gate; currently clean

# frontend
pnpm --dir frontend lint && pnpm --dir frontend typecheck && pnpm --dir frontend build

# infrastructure
terraform fmt -check -recursive infrastructure/terraform
helm lint infrastructure/helm/portal
docker build -f backend/Dockerfile -t cloud-provision/backend:ci .
docker build -f frontend/Dockerfile -t cloud-provision/frontend:ci ./frontend
```

CI (`.github/workflows/ci.yml`) runs all of the above: Lint (ruff, mypy strict,
bandit), Test (pip-audit + pytest with coverage), Frontend, Terraform
(fmt + validate), Helm (lint + dual-mode renders), Docker images, Actionlint.

## Documentation

- [Architecture decision records (ADR 0001–0011)](docs/adr/README.md) — the *why* behind the load-bearing choices.
- [Operations runbooks](docs/runbooks/README.md) — symptom-driven procedures for pipeline, execution, auth, observability, and secrets.
- [API reference](docs/api.md) — every route, its auth gate, and cross-cutting behaviour.
- [Guided demo script](docs/demo.md) — a 20-minute presenter walkthrough, Act 1–7.
- [Portfolio write-up](docs/portfolio.md) — narrative summary with honest limitations.
- [Glossary](docs/glossary.md) — project vocabulary (outbox, UoW, signals, guardrails…).

A screenshot-rich end-user guide (PDF) is generated from the running system for
non-technical readers.

## License

Portfolio / evaluation project — all rights reserved by the author.
