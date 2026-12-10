"""Enrichment use cases: score a stored event once, derive its finding.

Idempotent like ingestion: an event that already has an enrichment returns
it untouched (the consumer is at-least-once, the manual trigger endpoint can
be pressed twice). A fresh enrichment commits the enrichment row, the
finding when warranted, and the event's move to ``enriched`` - atomically.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from backend.application.ports import UnitOfWorkFactory
from backend.application.use_cases.events import MAX_LIST_LIMIT, MAX_SEARCH_LENGTH
from backend.domain.enrichment import Enrichment, enrich_event
from backend.domain.exceptions import ResourceNotFoundError, ValidationError
from backend.domain.finding import Finding, FindingStatus


@dataclass(frozen=True)
class EnrichResult:
    """The event's enrichment, its finding if any, and whether this call created them."""

    enrichment: Enrichment
    finding: Finding | None
    created: bool


@dataclass(frozen=True)
class FindingPage:
    """One page of findings in a single status."""

    items: list[Finding]
    total: int
    limit: int
    offset: int
    status: FindingStatus


class EnrichEvent:
    """Enrich one stored event exactly once."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(self, *, event_id: UUID) -> EnrichResult:
        async with self.uow_factory() as uow:
            event = await uow.events.by_id(event_id)
            if event is None:
                raise ResourceNotFoundError(f"Event {event_id} does not exist.")
            existing = await uow.enrichments.by_event(event_id)
            if existing is not None:
                finding = await uow.findings.by_event(event_id)
                return EnrichResult(enrichment=existing, finding=finding, created=False)
            enrichment, finding = enrich_event(event)
            await uow.enrichments.add(enrichment)
            if finding is not None:
                await uow.findings.add(finding)
            await uow.events.update(event.with_status("enriched"))
            await uow.commit()
        return EnrichResult(enrichment=enrichment, finding=finding, created=True)


class GetEnrichment:
    """An event's enrichment (and finding), or a 404-shaped domain error."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(self, *, event_id: UUID) -> tuple[Enrichment, Finding | None]:
        async with self.uow_factory() as uow:
            event = await uow.events.by_id(event_id)
            if event is None:
                raise ResourceNotFoundError(f"Event {event_id} does not exist.")
            enrichment = await uow.enrichments.by_event(event_id)
            if enrichment is None:
                raise ResourceNotFoundError(
                    f"Event {event_id} has not been enriched yet.",
                    details={"event_id": str(event_id)},
                )
            finding = await uow.findings.by_event(event_id)
        return enrichment, finding


class ListFindings:
    """Findings in one status, newest first."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(
        self,
        *,
        status: FindingStatus = "open",
        limit: int = 50,
        offset: int = 0,
        q: str | None = None,
    ) -> FindingPage:
        if not 1 <= limit <= MAX_LIST_LIMIT:
            raise ValidationError(f"limit must be between 1 and {MAX_LIST_LIMIT}.")
        if offset < 0:
            raise ValidationError("offset must not be negative.")
        normalized_q = q.strip() if q is not None else None
        if normalized_q == "":
            normalized_q = None
        if normalized_q is not None and len(normalized_q) > MAX_SEARCH_LENGTH:
            raise ValidationError(f"q must be at most {MAX_SEARCH_LENGTH} characters.")
        async with self.uow_factory() as uow:
            items = await uow.findings.list_by_status(
                status=status, limit=limit, offset=offset, q=normalized_q
            )
            total = await uow.findings.count_by_status(status=status, q=normalized_q)
        return FindingPage(items=items, total=total, limit=limit, offset=offset, status=status)


class GetFinding:
    """One finding by id, or :class:`ResourceNotFoundError`."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(self, *, finding_id: UUID) -> Finding:
        async with self.uow_factory() as uow:
            finding = await uow.findings.by_id(finding_id)
        if finding is None:
            raise ResourceNotFoundError(f"Finding {finding_id} does not exist.")
        return finding
