"""Request and response shapes for the events endpoints."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from backend.domain.event import EventStatus, SecurityEvent, Severity


class IngestRequest(BaseModel):
    """One producer submission. ``occurred_at`` must carry a timezone offset."""

    source: str = Field(min_length=1, max_length=128, examples=["guardduty"])
    external_id: str = Field(min_length=1, max_length=256, examples=["evt-01JZK3"])
    event_type: str = Field(min_length=1, max_length=128, examples=["unauthorized_api_call"])
    severity: Severity = Field(examples=["high"])
    title: str = Field(min_length=1, max_length=512, examples=["Console login without MFA"])
    summary: str | None = Field(default=None, max_length=2048)
    occurred_at: datetime = Field(examples=["2026-12-10T12:00:00Z"])
    payload: dict[str, object] = Field(default_factory=dict)


class EventResponse(BaseModel):
    """A stored event, including the producer's verbatim payload."""

    id: UUID
    tenant_id: UUID
    source: str
    external_id: str
    event_type: str
    severity: Severity
    title: str
    summary: str | None
    occurred_at: datetime
    received_at: datetime
    status: EventStatus
    payload: dict[str, object]

    @classmethod
    def from_domain(cls, event: SecurityEvent) -> EventResponse:
        return cls(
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


class EventListResponse(BaseModel):
    """One page of events plus the total across all pages."""

    events: list[EventResponse]
    total: int
    limit: int
    offset: int
