"""SQLAlchemy repository for the append-only audit log.

Bound to the Unit of Work's session: never opens one, never commits, and by
port contract offers no update or delete - entries are written once.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.audit import AuditEntry
from backend.infrastructure.models.audit import AuditEntryModel


class SqlAlchemyAuditRepository:
    """``AuditRepositoryPort`` over the Unit of Work's session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, entry: AuditEntry) -> None:
        self._session.add(_to_model(entry))

    async def list_recent(self, *, limit: int, offset: int) -> list[AuditEntry]:
        result = await self._session.execute(
            select(AuditEntryModel)
            .order_by(AuditEntryModel.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return [_to_domain(model) for model in result.scalars().all()]

    async def count(self) -> int:
        result = await self._session.execute(select(func.count(AuditEntryModel.id)))
        return int(result.scalar_one())


def _to_model(entry: AuditEntry) -> AuditEntryModel:
    return AuditEntryModel(
        id=entry.id,
        actor_id=entry.actor_id,
        action=entry.action,
        subject_type=entry.subject_type,
        subject_id=entry.subject_id,
        details=dict(entry.details),
        created_at=entry.created_at,
    )


def _to_domain(model: AuditEntryModel) -> AuditEntry:
    return AuditEntry(
        id=model.id,
        actor_id=model.actor_id,
        action=model.action,
        subject_type=model.subject_type,
        subject_id=model.subject_id,
        details=dict(model.details or {}),
        created_at=_aware(model.created_at),
    )


def _aware(value: datetime) -> datetime:
    """Read a stored timestamp as UTC when the dialect returned it naive (SQLite)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
