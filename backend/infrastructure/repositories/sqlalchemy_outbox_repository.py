"""SQLAlchemy repository for the transactional outbox.

Bound to the Unit of Work's session: never opens one, never commits. Writers
``add`` inside their business transaction; the relay ``fetch_due``s and
``save``s in short transactions of its own.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.exceptions import ResourceNotFoundError
from backend.domain.outbox import STATUSES, OutboxMessage, OutboxStatus
from backend.infrastructure.models.outbox import OutboxMessageModel


class SqlAlchemyOutboxRepository:
    """``OutboxRepositoryPort`` over the Unit of Work's session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, message: OutboxMessage) -> None:
        self._session.add(_to_model(message))

    async def fetch_due(self, *, now: datetime, limit: int) -> list[OutboxMessage]:
        result = await self._session.execute(
            select(OutboxMessageModel)
            .where(
                OutboxMessageModel.status == "pending",
                OutboxMessageModel.available_at <= now,
            )
            .order_by(OutboxMessageModel.created_at.asc())
            .limit(limit)
        )
        return [_to_domain(model) for model in result.scalars().all()]

    async def save(self, message: OutboxMessage) -> None:
        model = await self._session.get(OutboxMessageModel, message.id)
        if model is None:
            raise ResourceNotFoundError(f"Outbox message {message.id} does not exist.")
        _apply(model, message)
        await self._session.flush()


def _to_model(message: OutboxMessage) -> OutboxMessageModel:
    return OutboxMessageModel(
        id=message.id,
        topic=message.topic,
        partition_key=message.partition_key,
        payload=dict(message.payload),
        status=message.status,
        attempts=message.attempts,
        available_at=message.available_at,
        last_error=message.last_error,
        created_at=message.created_at,
        published_at=message.published_at,
    )


def _apply(model: OutboxMessageModel, message: OutboxMessage) -> None:
    model.status = message.status
    model.attempts = message.attempts
    model.available_at = message.available_at
    model.last_error = message.last_error
    model.published_at = message.published_at


def _to_domain(model: OutboxMessageModel) -> OutboxMessage:
    if model.status not in STATUSES:
        raise RuntimeError(f"Outbox row holds {model.status!r}, which is not a status.")
    return OutboxMessage(
        id=model.id,
        topic=model.topic,
        partition_key=model.partition_key,
        payload=dict(model.payload or {}),
        status=cast(OutboxStatus, model.status),
        attempts=model.attempts,
        available_at=_aware(model.available_at),
        last_error=model.last_error,
        created_at=_aware(model.created_at),
        published_at=_aware_or_none(model.published_at),
    )


def _aware(value: datetime) -> datetime:
    """Read a stored timestamp as UTC when the dialect returned it naive (SQLite)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _aware_or_none(value: datetime | None) -> datetime | None:
    return _aware(value) if value is not None else None
