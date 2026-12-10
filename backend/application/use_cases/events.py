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
from backend.domain.outbox import OutboxMessage

MAX_LIST_LIMIT = 200
MAX_SEARCH_LENGTH = 256

#: Topic the relay publishes stored-event notifications to (B4).
EVENT_RECEIVED_TOPIC = "security.events.received"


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
            # The notification is written in the SAME transaction (B4 outbox
            # pattern): either both rows commit or neither does, so a stored
            # event can never exist without its publication intent.
            await uow.outbox.add(_received_message(candidate))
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
        q: str | None = None,
    ) -> EventPage:
        if not 1 <= limit <= MAX_LIST_LIMIT:
            raise ValidationError(f"limit must be between 1 and {MAX_LIST_LIMIT}.")
        if offset < 0:
            raise ValidationError("offset must not be negative.")
        normalized_source = source.strip() if source is not None else None
        if normalized_source == "":
            raise ValidationError("source filter must not be empty.")
        normalized_q = q.strip() if q is not None else None
        if normalized_q == "":
            normalized_q = None
        if normalized_q is not None and len(normalized_q) > MAX_SEARCH_LENGTH:
            raise ValidationError(f"q must be at most {MAX_SEARCH_LENGTH} characters.")
        async with self.uow_factory() as uow:
            items = await uow.events.list_recent(
                limit=limit,
                offset=offset,
                severity=severity,
                source=normalized_source,
                q=normalized_q,
            )
            total = await uow.events.count(
                severity=severity, source=normalized_source, q=normalized_q
            )
        return EventPage(items=items, total=total, limit=limit, offset=offset)


def _received_message(event: SecurityEvent) -> OutboxMessage:
    """The publication intent for a freshly stored event, keyed by its source."""
    return OutboxMessage.create(
        topic=EVENT_RECEIVED_TOPIC,
        partition_key=event.source,
        payload={
            "event_id": str(event.id),
            "source": event.source,
            "external_id": event.external_id,
            "event_type": event.event_type,
            "severity": event.severity,
            "occurred_at": event.occurred_at.isoformat(),
        },
    )
