"""Escalation use cases: hand a finding to a wider audience, track it to close."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from backend.application.ports import UnitOfWorkFactory
from backend.application.use_cases.events import MAX_LIST_LIMIT
from backend.domain.audit import AuditEntry
from backend.domain.escalation import Escalation, EscalationStatus
from backend.domain.exceptions import ResourceNotFoundError, ValidationError


@dataclass(frozen=True)
class EscalationPage:
    """One page of escalations in a single status."""

    items: list[Escalation]
    total: int
    limit: int
    offset: int
    status: EscalationStatus


class EscalateFinding:
    """Open an escalation for one finding, with the actor's reason, audited."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(self, *, finding_id: UUID, actor_id: UUID, reason: str) -> Escalation:
        async with self.uow_factory() as uow:
            finding = await uow.findings.by_id(finding_id)
            if finding is None:
                raise ResourceNotFoundError(f"Finding {finding_id} does not exist.")
            escalation = Escalation.create(
                finding_id=finding.id,
                event_id=finding.event_id,
                reason=reason,
                severity=finding.severity,
            )
            await uow.escalations.add(escalation)
            await uow.audit.add(
                AuditEntry.create(
                    actor_id=actor_id,
                    action="finding.escalated",
                    subject_type="escalation",
                    subject_id=escalation.id,
                    details={
                        "finding_id": str(finding.id),
                        "event_id": str(finding.event_id),
                        "severity": finding.severity,
                    },
                )
            )
            await uow.commit()
        return escalation


class MoveEscalation:
    """Move an escalation forward (acknowledge/close), audited; same-status is a no-op."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(
        self, *, escalation_id: UUID, to_status: EscalationStatus, actor_id: UUID
    ) -> Escalation:
        async with self.uow_factory() as uow:
            escalation = await uow.escalations.by_id(escalation_id)
            if escalation is None:
                raise ResourceNotFoundError(f"Escalation {escalation_id} does not exist.")
            if escalation.status == to_status:
                return escalation
            updated = escalation.with_status(to_status)
            await uow.escalations.update(updated)
            await uow.audit.add(
                AuditEntry.create(
                    actor_id=actor_id,
                    action=f"escalation.{to_status}",
                    subject_type="escalation",
                    subject_id=escalation.id,
                    details={"from_status": escalation.status, "to_status": to_status},
                )
            )
            await uow.commit()
        return updated


class ListEscalations:
    """Escalations in one status, newest first."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(
        self,
        *,
        status: EscalationStatus = "open",
        limit: int = 50,
        offset: int = 0,
        finding_id: UUID | None = None,
    ) -> EscalationPage:
        if not 1 <= limit <= MAX_LIST_LIMIT:
            raise ValidationError(f"limit must be between 1 and {MAX_LIST_LIMIT}.")
        if offset < 0:
            raise ValidationError("offset must not be negative.")
        async with self.uow_factory() as uow:
            items = await uow.escalations.list_by_status(
                status=status, limit=limit, offset=offset, finding_id=finding_id
            )
            total = await uow.escalations.count_by_status(status=status, finding_id=finding_id)
        return EscalationPage(items=items, total=total, limit=limit, offset=offset, status=status)


class GetEscalation:
    """One escalation by id, or :class:`ResourceNotFoundError`."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(self, *, escalation_id: UUID) -> Escalation:
        async with self.uow_factory() as uow:
            escalation = await uow.escalations.by_id(escalation_id)
        if escalation is None:
            raise ResourceNotFoundError(f"Escalation {escalation_id} does not exist.")
        return escalation
