"""The mapped ``enrichments`` table (one enrichment run per event)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.infrastructure.models.base import Base


class EnrichmentModel(Base):
    """One enrichment result. Mapping only - the rules live in the domain."""

    __tablename__ = "enrichments"
    __table_args__ = (UniqueConstraint("event_id", name="enrichments_event_key"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    event_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    enricher: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(String(1024), nullable=False)
    indicators: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    signals: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    risk_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
