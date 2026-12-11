# 0002 — Unit of Work: one transaction per write use case

- **Status:** Accepted
- **Date:** 2026-12-11 (recorded; in force since B1/B2)

## Context

Write flows must be atomic: registering a user, approving a request, or
recording an event together with its outbox row (ADR-0003) must either all
land or none do. Ad-hoc session handling per endpoint historically produces
partial writes and leaked sessions.

## Decision

- A single concrete `SqlAlchemyUnitOfWork` in `infrastructure` exposes exactly
  its nine repositories, `commit()` and `rollback()`; `__aexit__` rolls back on
  exception.
- Every write use case follows one recipe:
  `async with uow_factory() as uow: …; await uow.commit()` — one UoW, one commit.
- Repositories receive the session from the UoW; they never commit, roll back,
  or open sessions.
- Test fakes mirror this shape: `FakeUnitOfWorkFactory` hands out distinct
  units over one shared in-memory store, because rows must outlive UoWs just
  as they do in a real database.

## Consequences

- Atomicity is structural rather than remembered per endpoint.
- Cross-aggregate writes inside one use case share one transaction — and one
  rollback domain, which callers must respect when composing use cases.
- The worker uses the same factory, so HTTP and async paths cannot drift apart.
