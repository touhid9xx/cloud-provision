"""SQLAlchemy repository for security events.

Bound to the Unit of Work's session: never opens one, never commits. The dedup
lookup is an ordinary read; the table's unique constraint on the same key is
what ultimately guarantees one row per producer retry.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from backend.domain.event import (
    EVENT_STATUSES,
    SEVERITIES,
    EventStatus,
    SecurityEvent,
    Severity,
)
from backend.domain.exceptions import ResourceNotFoundError
from backend.infrastructure.models.event import EventModel


class SqlAlchemyEventRepository:
    """``EventRepositoryPort`` over the Unit of Work's session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, event: SecurityEvent) -> None:
        self._session.add(_to_model(event))

    async def by_id(self, event_id: UUID) -> SecurityEvent | None:
        model = await self._session.get(EventModel, event_id)
        return _to_domain(model) if model is not None else None

    async def by_dedup_key(
        self, *, tenant_id: UUID, source: str, external_id: str
    ) -> SecurityEvent | None:
        result = await self._session.execute(
            select(EventModel).where(
                EventModel.tenant_id == tenant_id,
                EventModel.source == source,
                EventModel.external_id == external_id,
            )
        )
        model = result.scalar_one_or_none()
        return _to_domain(model) if model is not None else None

    async def update(self, event: SecurityEvent) -> None:
        model = await self._session.get(EventModel, event.id)
        if model is None:
            raise ResourceNotFoundError(f"Event {event.id} does not exist.")
        model.status = event.status
        await self._session.flush()

    async def list_recent(
        self,
        *,
        limit: int,
        offset: int,
        severity: Severity | None = None,
        source: str | None = None,
        q: str | None = None,
    ) -> list[SecurityEvent]:
        statement = select(EventModel).order_by(
            EventModel.occurred_at.desc(), EventModel.received_at.desc()
        )
        statement = _filtered(statement, severity=severity, source=source, q=q)
        result = await self._session.execute(statement.limit(limit).offset(offset))
        return [_to_domain(model) for model in result.scalars().all()]

    async def count(
        self,
        *,
        severity: Severity | None = None,
        source: str | None = None,
        q: str | None = None,
    ) -> int:
        statement = _filtered(
            select(func.count(EventModel.id)), severity=severity, source=source, q=q
        )
        result = await self._session.execute(statement)
        return int(result.scalar_one())


def _filtered(
    statement: Select[tuple[Any]],
    *,
    severity: Severity | None,
    source: str | None,
    q: str | None,
) -> Select[tuple[Any]]:
    """Apply the optional list filters to a select over ``events``."""
    if severity is not None:
        statement = statement.where(EventModel.severity == severity)
    if source is not None:
        statement = statement.where(EventModel.source == source)
    if q:
        pattern = f"%{q}%"
        statement = statement.where(
            or_(
                EventModel.title.ilike(pattern),
                EventModel.summary.ilike(pattern),
                EventModel.external_id.ilike(pattern),
            )
        )
    return statement


def _to_model(event: SecurityEvent) -> EventModel:
    return EventModel(
        id=event.id,
        tenant_id=event.tenant_id,
        source=event.source,
        external_id=event.external_id,
        event_type=event.event_type,
        severity=event.severity,
        title=event.title,
        summary=event.summary,
        occurred_at=event.occurred_at,
        received_at=event.received_at,
        status=event.status,
        payload=dict(event.payload),
    )


def _to_domain(model: EventModel) -> SecurityEvent:
    if model.severity not in SEVERITIES:
        raise RuntimeError(f"Event row holds {model.severity!r}, which is not a severity.")
    if model.status not in EVENT_STATUSES:
        raise RuntimeError(f"Event row holds {model.status!r}, which is not a known status.")
    return SecurityEvent(
        id=model.id,
        tenant_id=model.tenant_id,
        source=model.source,
        external_id=model.external_id,
        event_type=model.event_type,
        severity=cast(Severity, model.severity),
        title=model.title,
        summary=model.summary,
        occurred_at=_aware(model.occurred_at),
        received_at=_aware(model.received_at),
        status=cast(EventStatus, model.status),
        payload=dict(model.payload or {}),
    )


def _aware(value: datetime) -> datetime:
    """Read a stored timestamp as UTC when the dialect returned it naive (SQLite)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
