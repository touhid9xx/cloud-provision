"""SQLAlchemy repository for enrichment results.

Bound to the Unit of Work's session: never opens one, never commits. One row
per event - the unique constraint is the backstop behind the use case's
already-enriched check.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.enrichment import Enrichment
from backend.infrastructure.models.enrichment import EnrichmentModel


class SqlAlchemyEnrichmentRepository:
    """``EnrichmentRepositoryPort`` over the Unit of Work's session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, enrichment: Enrichment) -> None:
        self._session.add(_to_model(enrichment))

    async def by_event(self, event_id: UUID) -> Enrichment | None:
        result = await self._session.execute(
            select(EnrichmentModel).where(EnrichmentModel.event_id == event_id)
        )
        model = result.scalar_one_or_none()
        return _to_domain(model) if model is not None else None


def _to_model(enrichment: Enrichment) -> EnrichmentModel:
    return EnrichmentModel(
        id=enrichment.id,
        event_id=enrichment.event_id,
        enricher=enrichment.enricher,
        summary=enrichment.summary,
        indicators=list(enrichment.indicators),
        signals=list(enrichment.signals),
        risk_score=enrichment.risk_score,
        created_at=enrichment.created_at,
    )


def _to_domain(model: EnrichmentModel) -> Enrichment:
    return Enrichment(
        id=model.id,
        event_id=model.event_id,
        enricher=model.enricher,
        summary=model.summary,
        indicators=tuple(model.indicators or []),
        signals=tuple(model.signals or []),
        risk_score=model.risk_score,
        created_at=_aware(model.created_at),
    )


def _aware(value: datetime) -> datetime:
    """Read a stored timestamp as UTC when the dialect returned it naive (SQLite)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
