"""SQLAlchemy repository for escalations.

Bound to the Unit of Work's session: never opens one, never commits.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import cast
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.escalation import ESCALATION_STATUSES, Escalation, EscalationStatus
from backend.domain.event import SEVERITIES, Severity
from backend.domain.exceptions import ResourceNotFoundError
from backend.infrastructure.models.escalation import EscalationModel


class SqlAlchemyEscalationRepository:
    """``EscalationRepositoryPort`` over the Unit of Work's session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, escalation: Escalation) -> None:
        self._session.add(_to_model(escalation))

    async def by_id(self, escalation_id: UUID) -> Escalation | None:
        model = await self._session.get(EscalationModel, escalation_id)
        return _to_domain(model) if model is not None else None

    async def list_by_status(
        self,
        *,
        status: EscalationStatus,
        limit: int,
        offset: int,
        finding_id: UUID | None = None,
    ) -> list[Escalation]:
        statement = (
            select(EscalationModel)
            .where(EscalationModel.status == status)
            .order_by(EscalationModel.created_at.desc())
        )
        if finding_id is not None:
            statement = statement.where(EscalationModel.finding_id == finding_id)
        result = await self._session.execute(statement.limit(limit).offset(offset))
        return [_to_domain(model) for model in result.scalars().all()]

    async def count_by_status(
        self, *, status: EscalationStatus, finding_id: UUID | None = None
    ) -> int:
        statement = select(func.count(EscalationModel.id)).where(EscalationModel.status == status)
        if finding_id is not None:
            statement = statement.where(EscalationModel.finding_id == finding_id)
        result = await self._session.execute(statement)
        return int(result.scalar_one())

    async def update(self, escalation: Escalation) -> None:
        model = await self._session.get(EscalationModel, escalation.id)
        if model is None:
            raise ResourceNotFoundError(f"Escalation {escalation.id} does not exist.")
        model.status = escalation.status
        model.resolved_at = escalation.resolved_at
        await self._session.flush()


def _to_model(escalation: Escalation) -> EscalationModel:
    return EscalationModel(
        id=escalation.id,
        finding_id=escalation.finding_id,
        event_id=escalation.event_id,
        reason=escalation.reason,
        severity=escalation.severity,
        status=escalation.status,
        created_at=escalation.created_at,
        resolved_at=escalation.resolved_at,
    )


def _to_domain(model: EscalationModel) -> Escalation:
    if model.severity not in SEVERITIES:
        raise RuntimeError(f"Escalation row holds {model.severity!r}, which is not a severity.")
    if model.status not in ESCALATION_STATUSES:
        raise RuntimeError(f"Escalation row holds {model.status!r}, which is not a status.")
    return Escalation(
        id=model.id,
        finding_id=model.finding_id,
        event_id=model.event_id,
        reason=model.reason,
        severity=cast(Severity, model.severity),
        status=cast(EscalationStatus, model.status),
        created_at=_aware(model.created_at),
        resolved_at=_aware_or_none(model.resolved_at),
    )


def _aware(value: datetime) -> datetime:
    """Read a stored timestamp as UTC when the dialect returned it naive (SQLite)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _aware_or_none(value: datetime | None) -> datetime | None:
    return _aware(value) if value is not None else None
