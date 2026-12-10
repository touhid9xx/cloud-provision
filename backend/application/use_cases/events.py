"""Event ingestion and reads: the pipeline's front door.

Ingestion is idempotent by construction. A producer may retry a submit, or a
broker may redeliver a message; either way the dedup key
``(tenant_id, source, external_id)`` resolves to the event already stored and
``created`` says so. A duplicate opens a read-only Unit of Work and commits
nothing - a fresh event is the only write, committed exactly once.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from backend.application.ports import UnitOfWorkFactory
from backend.domain.event import SecurityEvent, Severity
from backend.domain.exceptions import ResourceNotFoundError, ValidationError

MAX_LIST_LIMIT = 200


@dataclass(frozen=True)
class IngestResult:
    """The stored event, and whether this call created it (``False`` = duplicate)."""

    event: SecurityEvent
    created: bool


@dataclass(frozen=True)
class EventPage:
    """One page of events, newest first, with the total across all pages."""

    items: list[SecurityEvent]
    total: int
    limit: int
    offset: int


class IngestEvent:
    """Store a producer's event once, however many times it is submitted."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(
        self,
        *,
        tenant_id: UUID,
        source: str,
        external_id: str,
        event_type: str,
        severity: Severity,
        title: str,
        summary: str | None = None,
        occurred_at: datetime,
        payload: Mapping[str, object] | None = None,
    ) -> IngestResult:
        # Validation happens before any Unit of Work is opened: a malformed
        # submission must not touch the database at all.
        candidate = SecurityEvent.create(
            tenant_id=tenant_id,
            source=source,
            external_id=external_id,
            event_type=event_type,
            severity=severity,
            title=title,
            summary=summary,
            occurred_at=occurred_at,
            payload=payload,
        )
        async with self.uow_factory() as uow:
            existing = await uow.events.by_dedup_key(
                tenant_id=candidate.tenant_id,
                source=candidate.source,
                external_id=candidate.external_id,
            )
            if existing is not None:
                return IngestResult(event=existing, created=False)
            await uow.events.add(candidate)
            await uow.commit()
        return IngestResult(event=candidate, created=True)


class GetEvent:
    """One event by id, or :class:`ResourceNotFoundError`."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(self, *, event_id: UUID) -> SecurityEvent:
        async with self.uow_factory() as uow:
            event = await uow.events.by_id(event_id)
        if event is None:
            raise ResourceNotFoundError(f"Event {event_id} does not exist.")
        return event


class ListEvents:
    """A page of received events, newest first."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        severity: Severity | None = None,
        source: str | None = None,
    ) -> EventPage:
        if not 1 <= limit <= MAX_LIST_LIMIT:
            raise ValidationError(f"limit must be between 1 and {MAX_LIST_LIMIT}.")
        if offset < 0:
            raise ValidationError("offset must not be negative.")
        normalized_source = source.strip() if source is not None else None
        if normalized_source == "":
            raise ValidationError("source filter must not be empty.")
        async with self.uow_factory() as uow:
            items = await uow.events.list_recent(
                limit=limit, offset=offset, severity=severity, source=normalized_source
            )
            total = await uow.events.count(severity=severity, source=normalized_source)
        return EventPage(items=items, total=total, limit=limit, offset=offset)
