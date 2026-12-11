# Guided demo script — Cloud Provision Portal

A ~20-minute presenter walkthrough from public landing page to a real
Terraform execution. Everything runs against the local Floci emulator:
**$0 AWS spend, real Terraform semantics.**

## Before you present (setup checklist)

- [ ] Stack up: `docker compose up -d`, backend, worker, frontend (README
      quick start) — or the prod compose. Worker **must** be running or Act 3
      stalls (runbook 03).
- [ ] Fresh or known-state DB. On a fresh DB the first registration becomes
      admin (Act 2 creates it live — that's part of the show).
- [ ] **Pre-warm Terraform**: execute one throwaway S3 request before the demo
      so the provider is in the plugin cache; a cold first apply takes minutes
      (say so on stage if you skip this).
- [ ] Optional second browser/profile signed in as a non-admin (viewer) for the
      requester/approver separation in Act 5.
- [ ] Fallback: the screenshot user guide (`Cloud-Provision-User-Guide.pdf` at
      the repo root, if generated in this checkout) covers every screen below.
- [ ] Grafana tab ready (Act 6): `http://127.0.0.1:3001` → *Portal Overview*.

## Running order

| Act | Time | Screen | Story beat |
|---|---:|---|---|
| 1 | 2 min | `/` (signed out) | What this is; service selector; GDPR/contact |
| 2 | 2 min | `/register`, `/login`, `/dashboard` | First account = admin; dashboard at a glance |
| 3 | 4 min | `/events/new` → `/events/{id}` | Risky event in → worker enriches → finding derived |
| 4 | 3 min | `/findings/{id}`, `/escalations`, `/audit` | Triage, escalate, audit trail |
| 5 | 6 min | `/provisioning/new` → detail | Chips + cost cap → approve → real Terraform execute |
| 6 | 2 min | Grafana / Prometheus / `/readyz` | It's observable, not just functional |
| 7 | 1 min | `/` | Recap + honest limitations + Q&A |

## Act 1 — The public face (signed out)

Open `/` in a private window. Narration points, in order:

1. Hero: *"Provision AWS infrastructure in minutes, not in meetings."*
2. **Interactive service selector** — click S3, VPC, EKS…; point out the honest
   status line: S3/VPC/IAM/KMS *execute* today; EKS/MSK/ElastiCache modules
   validate but execute later. (This honesty is a feature.)
3. Scroll: how-it-works (Request → Approve → Execute → Audit), why-engineers.
4. Footer: **Contact** (mailto form — stores nothing server-side) and
   **Privacy & GDPR** (retention 365d events / 730d audit, rights, consent
   banner — essential-only, there are no tracker cookies).

## Act 2 — Accounts & dashboard

1. `/register` as `admin@example.com`. Narrate: *"First account on a fresh
   database becomes admin automatically — otherwise nobody could mint one."*
   Password needs 12+ chars with upper/lower/digit/symbol.
2. Land on `/dashboard`: account card + role badge, recent events, open
   findings, pending provisioning, severity mix below.
3. One-liner on roles: admin approves & executes; operator ingests/triages;
   viewer is read-only — enforced by the API, buttons merely hide.

## Act 3 — Event → enrichment → finding (the pipeline)

1. `/events/new` (admin/operator only). Enter exactly:
   - Source `guardduty`, External ID `evt-demo-1`, Type
     `unauthorized_api_call`, Severity `high`, Title `Console login without MFA`
   - Occurred: a recent time (UTC `Z` safest)
   - Payload:
     ```json
     {"mfa_present": false, "failed_attempts": 7, "ip": "203.0.113.9",
      "user": "alice", "user_agent": "curl/8.0"}
     ```
   - Narrate dedup: submitting again returns the *same* event
     (`source + external_id` is the idempotency key) — do it live, it's cheap.
2. Open the event detail. Within seconds the worker's enrichment consumer
   (via the transactional outbox) scores it: MFA absent, repeated failures,
   automation user-agent… → **risk score ≥ 40 derives a finding**; severity is
   the max of reported and derived. (Impatient? *Enrich now* does the same on
   demand.)
3. Contrast (optional, 30s): ingest a benign `health_check`/`info` event —
   enriched, but **no finding**. The threshold is the point.

## Act 4 — Triage, escalation, audit

1. `/findings` → open the finding → **Acknowledge**, then **Escalate** with a
   human reason (*"needs IR lead review"* — narration: reasons are mandatory
   because the audit log is forever; "help" teaches nothing).
2. `/escalations`: show it in the open list; close it here or on the finding.
3. `/audit` (admin): the same actions, timestamped, with actor and from→to
   detail. *"Proof, not vibes."* Note lifecycle is forward-only —
   `open → acknowledged → closed`, closed is terminal.

## Act 5 — Provisioning: request → approve → execute

1. `/provisioning/new`. Click the **S3 chip** (radiogroup, not a dropdown),
   hover the ⓘ tooltips: region `us-east-1`, name `demo-bucket-{initials}`,
   estimate `12.50`, config `{}`.
2. **Live guardrail demo:** bump the estimate to `999` and submit — refused
   *before storage* with estimate + cap ($500 default) in the error. Fix it
   back to `12.50`, submit for real.
3. (Two-person version: the viewer submits; switch to the admin browser.)
   On the request detail, **Approve** as admin. Narrate the lifecycle:
   `pending_approval → approved → executing → executed|failed`.
4. **Execute via Terraform.** Real `init → plan → apply`, ~1–3 min warm
   (longer cold). While it runs, narrate: stateless scratch workdir, library
   module, plugin cache, outcome recorded either way — failures land as
   `failed` with `failure_reason`, never a bare 500.
5. Show the executed detail: decision record + `Apply complete` output tail.
   Then open a second, still-pending VPC request (`guide-demo-vpc` style) to
   show the queue state. Optional honesty beat: *"No destroy button yet —
   cleanup is an operator action in Floci; that's documented, not hidden."*

## Act 6 — Observability (2 minutes, three glances)

1. **Grafana → Portal Overview**: backend up, request rate, 5xx ratio, p95.
2. **Prometheus → Targets**: `portal-backend` UP (15s scrape).
3. `GET /readyz` in a tab: db/redis/kafka gate readiness; llm/outbox/floci
   informational. Mention opt-in tracing: `OTEL_TRACING_ENABLED=true` → Jaeger.

## Act 7 — Close

Recap in one breath: *events in, findings triaged, requests approved against
guardrails, Terraform executed, everything audited and observable.*
Limitations to state plainly (builds trust): cost cap is per-request intake,
not an aggregate billing ledger; EKS/MSK/ElastiCache execution pending
emulator support; no destroy lifecycle; tokens in localStorage are an accepted
trade-off with a documented BFF upgrade path (ADR-0009).

Seed Q&A prompts if the room is quiet: "What stops a viewer approving their
own request?" (API role enforcement) · "What if Kafka is down during ingest?"
(outbox retains, relay retries, DLQ after 10 attempts) · "Where's the state
file?" (nowhere — stateless by design, ADR-0008).

## Presenter fallback ladder

1. Live system slow → narrate over the execution spinner; poll, don't resubmit
   (re-executing a finished request is a no-op; a second submit ≠ retry).
2. Worker not enriching → press **Enrich now** and say why that button exists.
3. Total local failure → user-guide screenshots per act; the story survives.
