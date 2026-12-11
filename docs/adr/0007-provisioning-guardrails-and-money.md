# 0007 — Provisioning guardrails before writes; money as integer cents

- **Status:** Accepted
- **Date:** 2026-12-11 (recorded; implemented in B7)

## Context

Self-service provisioning spends real money. A request that is malformed,
unsupported, or over budget must be refused *before* it is stored — let alone
executed — and cost arithmetic must never drift through binary floating point.

## Decision

- **Allowlist first**: only approved module types (`vpc, eks, msk,
  elasticache, iam, kms, s3` by default, `PROVISIONING_APPROVED_MODULES`) can
  be requested.
- **Cost cap second**: the estimated monthly cost is checked against
  `PROVISIONING_MONTHLY_COST_CAP` (default **$500**) at intake; over-cap
  requests are refused with the estimate and cap in the error so the requester
  can re-plan.
- **Money is integer cents** in the domain and database; dollars exist only at
  the API edge (`estimated_monthly_cost_dollars`).
- Both checks run before any write, inside the intake use case; approvals,
  executions, and account changes are audit-logged (append-only).

## Consequences

- Bad requests never reach storage, review queues, or Terraform.
- The cap is a per-request intake guardrail, not an aggregate billing ledger —
  portfolio-scale honesty: total organizational spend still needs cloud-side
  budgets (noted as future work in the runbooks).
- Integer cents make estimates, caps, and comparisons exact and testable.
