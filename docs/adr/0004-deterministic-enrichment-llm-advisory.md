# 0004 — Deterministic enrichment first; LLM advisory optional and on-demand

- **Status:** Accepted
- **Date:** 2026-12-11 (recorded; enrichment in B5, advisory in B9)

## Context

Raw security events are too noisy to triage directly. An LLM could summarise
them, but it is slow, non-deterministic, costs money per call, and can be
unavailable — none of which may block ingestion or enrichment.

## Decision

- **Enrichment is deterministic** (`payload-signals/v1`): weighted rules over
  the event payload (MFA absent, unseen IP, repeated auth failures, automation
  user-agent, unauthorized API call type, reported severity…) produce a risk
  score 0–100 with the contributing signals recorded.
- Score **≥ 40 derives a finding**; finding severity is
  `max(reported severity, score-derived severity)`. Enrichment runs
  asynchronously via the outbox relay and the worker's enrichment consumer, or
  on demand via the API.
- **The LLM is advisory only**: an on-demand endpoint over pluggable adapters
  (OpenCode / Fake / Disabled) attached to an enrichment. The disabled adapter
  returns 503, which the UI renders as a calm note. The LLM health probe is
  informational in `/readyz` and never gates readiness.

## Consequences

- Pipeline behaviour is reproducible and unit-testable; findings appear even
  with no LLM configured.
- Advisory output is clearly framed as a suggestion, never as pipeline truth.
- Rule tuning is a code change with tests, not a prompt edit — slower to adapt
  to novel attack shapes, but auditable.
