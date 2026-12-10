"""EnrichEvent/ListFindings over in-memory fakes: once-only, atomic, exact."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from backend.application.ports import UnitOfWorkFactory
from backend.application.use_cases.enrichment import EnrichEvent, GetFinding, ListFindings
from backend.application.use_cases.events import IngestEvent
from backend.domain.exceptions import ResourceNotFoundError
from backend.tests.fakes import FakeUnitOfWorkFactory

TENANT = UUID("00000000-0000-0000-0000-000000000001")


def _factory(uow: FakeUnitOfWorkFactory) -> UnitOfWorkFactory:
    return cast(UnitOfWorkFactory, uow)


@pytest.fixture
def uow() -> FakeUnitOfWorkFactory:
    return FakeUnitOfWorkFactory()


async def ingest(uow: FakeUnitOfWorkFactory, **overrides: Any) -> Any:
    fields: dict[str, Any] = {
        "tenant_id": TENANT,
        "source": "guardduty",
        "external_id": "evt-1",
        "event_type": "unauthorized_api_call",
        "severity": "high",
        "title": "Console login without MFA",
        "occurred_at": datetime.now(UTC) - timedelta(minutes=5),
        "payload": {"mfa_present": False, "failed_attempts": 7, "ip": "203.0.113.9"},
    }
    fields.update(overrides)
    return await IngestEvent(uow_factory=_factory(uow)).execute(**fields)


async def test_enrichment_creates_enrichment_finding_and_moves_status(
    uow: FakeUnitOfWorkFactory,
) -> None:
    stored = await ingest(uow)
    commits_before = uow.commit_count

    result = await EnrichEvent(uow_factory=_factory(uow)).execute(event_id=stored.event.id)

    assert result.created is True
    assert result.finding is not None
    assert result.enrichment.risk_score >= 40
    assert uow.commit_count == commits_before + 1
    event = await uow.repos.events.by_id(stored.event.id)
    assert event is not None
    assert event.status == "enriched"


async def test_enrichment_is_idempotent(uow: FakeUnitOfWorkFactory) -> None:
    stored = await ingest(uow)
    first = await EnrichEvent(uow_factory=_factory(uow)).execute(event_id=stored.event.id)
    commits_before = uow.commit_count

    second = await EnrichEvent(uow_factory=_factory(uow)).execute(event_id=stored.event.id)

    assert second.created is False
    assert second.enrichment.id == first.enrichment.id
    assert uow.commit_count == commits_before
    assert len(uow.repos.enrichments.items) == 1
    assert len(uow.repos.findings.items) == 1


async def test_a_quiet_event_enriches_without_a_finding(uow: FakeUnitOfWorkFactory) -> None:
    stored = await ingest(
        uow, event_type="health_check", severity="info", payload={}, external_id="evt-quiet"
    )

    result = await EnrichEvent(uow_factory=_factory(uow)).execute(event_id=stored.event.id)

    assert result.created is True
    assert result.finding is None
    assert result.enrichment.risk_score == 0


async def test_enriching_a_missing_event_is_not_found(uow: FakeUnitOfWorkFactory) -> None:
    with pytest.raises(ResourceNotFoundError):
        await EnrichEvent(uow_factory=_factory(uow)).execute(event_id=uuid4())
    assert uow.commit_count == 0


async def test_findings_list_and_get(uow: FakeUnitOfWorkFactory) -> None:
    stored = await ingest(uow)
    result = await EnrichEvent(uow_factory=_factory(uow)).execute(event_id=stored.event.id)
    assert result.finding is not None

    page = await ListFindings(uow_factory=_factory(uow)).execute(status="open")
    found = await GetFinding(uow_factory=_factory(uow)).execute(finding_id=result.finding.id)

    assert page.total == 1
    assert page.items[0].id == result.finding.id
    assert found.id == result.finding.id
    with pytest.raises(ResourceNotFoundError):
        await GetFinding(uow_factory=_factory(uow)).execute(finding_id=uuid4())


async def test_findings_search_matches_title_and_description(uow: FakeUnitOfWorkFactory) -> None:
    stored = await ingest(uow)
    await EnrichEvent(uow_factory=_factory(uow)).execute(event_id=stored.event.id)
    # Second, quieter event whose finding (if any) would not mention MFA.
    other = await ingest(
        uow,
        external_id="evt-other",
        event_type="unauthorized_api_call",
        severity="medium",
        title="Token replay from two regions",
        payload={"mfa_present": False},
    )
    await EnrichEvent(uow_factory=_factory(uow)).execute(event_id=other.event.id)

    by_title = await ListFindings(uow_factory=_factory(uow)).execute(q="token replay")
    by_description = await ListFindings(uow_factory=_factory(uow)).execute(q="risk signal")
    no_match = await ListFindings(uow_factory=_factory(uow)).execute(q="zzzz")

    assert by_title.total == 1
    assert by_title.items[0].event_id == other.event.id
    assert by_description.total == 2
    assert no_match.total == 0
