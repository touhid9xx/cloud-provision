"""Triage use cases: move findings forward, audit every real transition.

Rules live in the domain (``Finding.with_status``); this layer adds the
surrounding guarantees: exactly one commit per real transition, the source
event marked ``triaged`` by its first human action, and an audit entry naming
the actor. Re-requesting the current status is an idempotent no-op - no
write, no audit row, no error - so double-clicks and retries are harmless.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from backend.application.ports import UnitOfWorkFactory
from backend.application.use_cases.events import MAX_LIST_LIMIT
from backend.domain.audit import AuditEntry
from backend.domain.exceptions import ResourceNotFoundError, ValidationError
from backend.domain.finding import Finding, FindingStatus


@dataclass(frozen=True)
class AuditPage:
    """One page of audit entries, newest first."""

    items: list[AuditEntry]
    total: int
    limit: int
    offset: int


class TriageFinding:
    """Move one finding to a new status on behalf of ``actor_id``."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(
        self, *, finding_id: UUID, to_status: FindingStatus, actor_id: UUID
    ) -> Finding:
        async with self.uow_factory() as uow:
            finding = await uow.findings.by_id(finding_id)
            if finding is None:
                raise ResourceNotFoundError(f"Finding {finding_id} does not exist.")
            if finding.status == to_status:
                return finding
            updated = finding.with_status(to_status)
            await uow.findings.update(updated)
            event = await uow.events.by_id(finding.event_id)
            if event is not None and event.status != "triaged":
                await uow.events.update(event.with_status("triaged"))
            await uow.audit.add(
                AuditEntry.create(
                    actor_id=actor_id,
                    action=f"finding.{to_status}",
                    subject_type="finding",
                    subject_id=finding.id,
                    details={
                        "from_status": finding.status,
                        "to_status": to_status,
                        "event_id": str(finding.event_id),
                    },
                )
            )
            await uow.commit()
        return updated


class ListAudit:
    """Recent audit entries, newest first (admin surface)."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(self, *, limit: int = 50, offset: int = 0) -> AuditPage:
        if not 1 <= limit <= MAX_LIST_LIMIT:
            raise ValidationError(f"limit must be between 1 and {MAX_LIST_LIMIT}.")
        if offset < 0:
            raise ValidationError("offset must not be negative.")
        async with self.uow_factory() as uow:
            items = await uow.audit.list_recent(limit=limit, offset=offset)
            total = await uow.audit.count()
        return AuditPage(items=items, total=total, limit=limit, offset=offset)
