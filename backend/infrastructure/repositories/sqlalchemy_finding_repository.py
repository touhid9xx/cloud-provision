"""SQLAlchemy repository for findings.

Bound to the Unit of Work's session: never opens one, never commits.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import cast
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.event import SEVERITIES, Severity
from backend.domain.exceptions import ResourceNotFoundError
from backend.domain.finding import FINDING_STATUSES, Finding, FindingStatus
from backend.infrastructure.models.finding import FindingModel


class SqlAlchemyFindingRepository:
    """``FindingRepositoryPort`` over the Unit of Work's session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, finding: Finding) -> None:
        self._session.add(_to_model(finding))

    async def by_id(self, finding_id: UUID) -> Finding | None:
        model = await self._session.get(FindingModel, finding_id)
        return _to_domain(model) if model is not None else None

    async def by_event(self, event_id: UUID) -> Finding | None:
        result = await self._session.execute(
            select(FindingModel).where(FindingModel.event_id == event_id)
        )
        model = result.scalar_one_or_none()
        return _to_domain(model) if model is not None else None

    async def list_by_status(
        self,
        *,
        status: FindingStatus,
        limit: int,
        offset: int,
        q: str | None = None,
    ) -> list[Finding]:
        statement = (
            select(FindingModel)
            .where(FindingModel.status == status)
            .order_by(FindingModel.created_at.desc())
        )
        if q:
            pattern = f"%{q}%"
            statement = statement.where(
                or_(FindingModel.title.ilike(pattern), FindingModel.description.ilike(pattern))
            )
        result = await self._session.execute(statement.limit(limit).offset(offset))
        return [_to_domain(model) for model in result.scalars().all()]

    async def update(self, finding: Finding) -> None:
        model = await self._session.get(FindingModel, finding.id)
        if model is None:
            raise ResourceNotFoundError(f"Finding {finding.id} does not exist.")
        model.status = finding.status
        await self._session.flush()

    async def count_by_status(self, *, status: FindingStatus, q: str | None = None) -> int:
        statement = select(func.count(FindingModel.id)).where(FindingModel.status == status)
        if q:
            pattern = f"%{q}%"
            statement = statement.where(
                or_(FindingModel.title.ilike(pattern), FindingModel.description.ilike(pattern))
            )
        result = await self._session.execute(statement)
        return int(result.scalar_one())


def _to_model(finding: Finding) -> FindingModel:
    return FindingModel(
        id=finding.id,
        event_id=finding.event_id,
        enrichment_id=finding.enrichment_id,
        title=finding.title,
        severity=finding.severity,
        description=finding.description,
        status=finding.status,
        created_at=finding.created_at,
    )


def _to_domain(model: FindingModel) -> Finding:
    if model.severity not in SEVERITIES:
        raise RuntimeError(f"Finding row holds {model.severity!r}, which is not a severity.")
    if model.status not in FINDING_STATUSES:
        raise RuntimeError(f"Finding row holds {model.status!r}, which is not a status.")
    return Finding(
        id=model.id,
        event_id=model.event_id,
        enrichment_id=model.enrichment_id,
        title=model.title,
        severity=cast(Severity, model.severity),
        description=model.description,
        status=cast(FindingStatus, model.status),
        created_at=_aware(model.created_at),
    )


def _aware(value: datetime) -> datetime:
    """Read a stored timestamp as UTC when the dialect returned it naive (SQLite)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
