# 0001 — Clean-architecture layers with enforced import direction

- **Status:** Accepted
- **Date:** 2026-12-11 (recorded; in force since B1)

## Context

One codebase serves two processes (API and worker) and several integration
points (Postgres, Kafka, Redis, Terraform subprocess, an LLM). Without
boundaries, framework and vendor types leak into business rules, and tests end
up needing the whole infrastructure.

## Decision

Strict layers with a single allowed import direction:

```
domain  →  application  →  infrastructure  →  interfaces  →  composition
core (config/logging/crypto) imports no layer
```

- `domain` — pure Python entities and rules.
- `application` — use cases written against `typing.Protocol` ports; no
  FastAPI/SQLAlchemy/Kafka/Redis/subprocess imports.
- `infrastructure` — adapter implementations (never imports `interfaces` or
  `composition`).
- `interfaces` — FastAPI routes/schemas/middleware (never imports
  `infrastructure`; only `composition` wires both sides).
- Import root is the repo root (`backend.<layer>.<module>`), so API and worker
  share one package.

The rules are not conventions — `backend/tests/architecture/test_architecture.py`
fails the build when an import crosses a boundary.

## Consequences

- Use cases are unit-testable against in-memory fakes; integration concerns
  live at the edges.
- Wiring takes more ceremony (composition root, ports, container).
- Renaming layers is a deliberate, test-breaking change — which is the point.
