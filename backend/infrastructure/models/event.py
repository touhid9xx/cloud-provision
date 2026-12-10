"""The mapped ``events`` table: wide typed columns plus the producer payload.

``payload`` is JSON (JSONB on PostgreSQL): the producer's own detail, kept
verbatim. The typed columns are what later stages query and reason about, so
they stay narrow and constrained; the payload is where producer-specific
shape lives without a migration per source.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, Index, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.infrastructure.models.base import Base


class EventModel(Base):
    """One received security event row. Mapping only - rules live in the domain."""

    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("tenant_id", "source", "external_id", name="events_dedup_key"),
        Index("ix_events_occurred_at", "occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    source: Mapped[str] = mapped_column(String(128), nullable=False)
    external_id: Mapped[str] = mapped_column(String(256), nullable=False)
    event_type: Mapped[str] = mapped_column(String(128), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    summary: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="received")
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
