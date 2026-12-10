"""Triage rules and use case: forward-only moves, audit, idempotent no-ops."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from backend.application.ports import UnitOfWorkFactory
from backend.application.use_cases.enrichment import EnrichEvent
from backend.application.use_cases.events import IngestEvent
from backend.application.use_cases.triage import ListAudit, TriageFinding
from backend.domain.exceptions import ResourceNotFoundError, ValidationError
from backend.domain.finding import Finding
from backend.tests.fakes import FakeUnitOfWorkFactory

TENANT = UUID("00000000-0000-0000-0000-000000000001")
ACTOR = uuid4()
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def _factory(uow: FakeUnitOfWorkFactory) -> UnitOfWorkFactory:
    return cast(UnitOfWorkFactory, uow)


@pytest.fixture
def uow() -> FakeUnitOfWorkFactory:
    return FakeUnitOfWorkFactory()


def make_finding() -> Finding:
    return Finding.create(
        event_id=uuid4(),
        enrichment_id=uuid4(),
        title="Potential incident: test",
        severity="high",
        description="test",
        now=NOW,
    )


# --------------------------------------------------------------------------------------
# Domain transition rules
# --------------------------------------------------------------------------------------
def test_forward_transitions_are_allowed() -> None:
    finding = make_finding()

    assert finding.with_status("acknowledged").status == "acknowledged"
    assert finding.with_status("closed").status == "closed"
    assert finding.with_status("acknowledged").with_status("closed").status == "closed"


@pytest.mark.parametrize(
    ("current", "target"),
    [
        ("open", "open"),
        ("acknowledged", "open"),
        ("acknowledged", "acknowledged"),
        ("closed", "open"),
        ("closed", "acknowledged"),
        ("closed", "closed"),
    ],
)
def test_illegal_transitions_are_refused(current: str, target: str) -> None:
    finding = make_finding()
    if current != "open":
        finding = finding.with_status(current)  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        finding.with_status(target)  # type: ignore[arg-type]


# --------------------------------------------------------------------------------------
# Use case
# --------------------------------------------------------------------------------------
async def enriched_finding(uow: FakeUnitOfWorkFactory) -> tuple[UUID, UUID]:
    fields: dict[str, Any] = {
        "tenant_id": TENANT,
        "source": "guardduty",
        "external_id": "evt-triage-1",
        "event_type": "unauthorized_api_call",
        "severity": "high",
        "title": "Console login without MFA",
        "occurred_at": datetime.now(UTC) - timedelta(minutes=5),
        "payload": {"mfa_present": False, "failed_attempts": 7},
    }
    ingested = await IngestEvent(uow_factory=_factory(uow)).execute(**fields)
    enriched = await EnrichEvent(uow_factory=_factory(uow)).execute(event_id=ingested.event.id)
    assert enriched.finding is not None
    return ingested.event.id, enriched.finding.id


async def test_triage_acknowledges_audits_and_triages_the_event(
    uow: FakeUnitOfWorkFactory,
) -> None:
    event_id, finding_id = await enriched_finding(uow)
    commits_before = uow.commit_count

    updated = await TriageFinding(uow_factory=_factory(uow)).execute(
        finding_id=finding_id, to_status="acknowledged", actor_id=ACTOR
    )

    assert updated.status == "acknowledged"
    assert uow.commit_count == commits_before + 1
    event = await uow.repos.events.by_id(event_id)
    assert event is not None
    assert event.status == "triaged"
    assert len(uow.repos.audit.items) == 1
    entry = uow.repos.audit.items[0]
    assert entry.actor_id == ACTOR
    assert entry.action == "finding.acknowledged"
    assert entry.subject_id == finding_id
    assert entry.details["from_status"] == "open"


async def test_same_status_is_an_idempotent_no_op(uow: FakeUnitOfWorkFactory) -> None:
    _, finding_id = await enriched_finding(uow)
    triage = TriageFinding(uow_factory=_factory(uow))
    await triage.execute(finding_id=finding_id, to_status="acknowledged", actor_id=ACTOR)
    commits_before = uow.commit_count

    again = await triage.execute(finding_id=finding_id, to_status="acknowledged", actor_id=ACTOR)

    assert again.status == "acknowledged"
    assert uow.commit_count == commits_before
    assert len(uow.repos.audit.items) == 1


async def test_an_illegal_move_writes_nothing(uow: FakeUnitOfWorkFactory) -> None:
    _, finding_id = await enriched_finding(uow)
    triage = TriageFinding(uow_factory=_factory(uow))
    await triage.execute(finding_id=finding_id, to_status="closed", actor_id=ACTOR)
    commits_before = uow.commit_count

    with pytest.raises(ValidationError):
        await triage.execute(finding_id=finding_id, to_status="open", actor_id=ACTOR)

    assert uow.commit_count == commits_before
    assert len(uow.repos.audit.items) == 1


async def test_triaging_a_missing_finding_is_not_found(uow: FakeUnitOfWorkFactory) -> None:
    with pytest.raises(ResourceNotFoundError):
        await TriageFinding(uow_factory=_factory(uow)).execute(
            finding_id=uuid4(), to_status="closed", actor_id=ACTOR
        )


async def test_audit_listing_pages_newest_first(uow: FakeUnitOfWorkFactory) -> None:
    _, finding_id = await enriched_finding(uow)
    triage = TriageFinding(uow_factory=_factory(uow))
    await triage.execute(finding_id=finding_id, to_status="acknowledged", actor_id=ACTOR)
    await triage.execute(finding_id=finding_id, to_status="closed", actor_id=ACTOR)

    page = await ListAudit(uow_factory=_factory(uow)).execute(limit=1, offset=0)

    assert page.total == 2
    assert page.items[0].action == "finding.closed"
