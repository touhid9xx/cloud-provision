"""IngestEvent/GetEvent/ListEvents over in-memory fakes.

The rules under test: one Unit of Work and one commit per fresh event,
nothing committed for a duplicate, and validation before any Unit of Work
opens - so a malformed submission cannot touch storage at all.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from backend.application.ports import UnitOfWorkFactory
from backend.application.use_cases.events import GetEvent, IngestEvent, ListEvents
from backend.domain.exceptions import ResourceNotFoundError, ValidationError
from backend.tests.fakes import FakeUnitOfWorkFactory

TENANT = UUID("00000000-0000-0000-0000-000000000001")


def _factory(uow: FakeUnitOfWorkFactory) -> UnitOfWorkFactory:
    """The fake factory as use cases see it (same cast as the auth tests)."""
    return cast(UnitOfWorkFactory, uow)


def kwargs(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "tenant_id": TENANT,
        "source": "guardduty",
        "external_id": "evt-1",
        "event_type": "unauthorized_api_call",
        "severity": "high",
        "title": "Console login without MFA",
        "occurred_at": datetime.now(UTC) - timedelta(minutes=5),
        "payload": {"user": "alice"},
    }
    fields.update(overrides)
    return fields


async def ingest(uow: FakeUnitOfWorkFactory, **overrides: Any) -> Any:
    return await IngestEvent(uow_factory=_factory(uow)).execute(**kwargs(**overrides))


@pytest.fixture
def uow() -> FakeUnitOfWorkFactory:
    return FakeUnitOfWorkFactory()


async def test_a_fresh_event_is_stored_with_one_commit(uow: FakeUnitOfWorkFactory) -> None:
    result = await ingest(uow)

    assert result.created is True
    assert result.event.status == "received"
    assert await uow.repos.events.count() == 1
    # The publication intent committed atomically with the event (B4 outbox).
    assert len(uow.repos.outbox.items) == 1
    outbox_message = uow.repos.outbox.items[0]
    assert outbox_message.topic == "security.events.received"
    assert outbox_message.partition_key == "guardduty"
    assert outbox_message.payload["event_id"] == str(result.event.id)
    assert outbox_message.status == "pending"
    assert len(uow.units) == 1
    assert uow.commit_count == 1
    assert uow.rollback_count == 0


async def test_a_duplicate_returns_the_existing_event_without_a_commit(
    uow: FakeUnitOfWorkFactory,
) -> None:
    first = await ingest(uow)
    commits_before = uow.commit_count

    second = await ingest(uow, title="Same key, different title")

    assert second.created is False
    assert second.event.id == first.event.id
    assert second.event.title == "Console login without MFA"  # the stored copy wins
    assert uow.commit_count == commits_before
    assert await uow.repos.events.count() == 1
    assert len(uow.repos.outbox.items) == 1  # no second publication intent


async def test_the_same_external_id_from_another_source_is_a_new_event(
    uow: FakeUnitOfWorkFactory,
) -> None:
    await ingest(uow)
    other = await ingest(uow, source="cloudtrail")

    assert other.created is True
    assert await uow.repos.events.count() == 2


async def test_an_invalid_event_opens_no_unit_of_work(uow: FakeUnitOfWorkFactory) -> None:
    with pytest.raises(ValidationError):
        await ingest(uow, title="   ")

    assert uow.units == []


async def test_get_returns_the_stored_event(uow: FakeUnitOfWorkFactory) -> None:
    stored = await ingest(uow)

    found = await GetEvent(uow_factory=_factory(uow)).execute(event_id=stored.event.id)

    assert found.id == stored.event.id


async def test_get_a_missing_event_is_not_found(uow: FakeUnitOfWorkFactory) -> None:
    with pytest.raises(ResourceNotFoundError):
        await GetEvent(uow_factory=_factory(uow)).execute(event_id=uuid4())


async def test_list_pages_newest_first_with_the_total(uow: FakeUnitOfWorkFactory) -> None:
    base = datetime.now(UTC) - timedelta(hours=1)
    for index in range(3):
        await ingest(uow, external_id=f"evt-{index}", occurred_at=base + timedelta(minutes=index))

    page = await ListEvents(uow_factory=_factory(uow)).execute(limit=2, offset=0)

    assert page.total == 3
    assert [event.external_id for event in page.items] == ["evt-2", "evt-1"]
    rest = await ListEvents(uow_factory=_factory(uow)).execute(limit=2, offset=2)
    assert [event.external_id for event in rest.items] == ["evt-0"]


@pytest.mark.parametrize(("limit", "offset"), [(0, 0), (201, 0), (50, -1)])
async def test_list_rejects_out_of_range_paging(
    uow: FakeUnitOfWorkFactory, limit: int, offset: int
) -> None:
    with pytest.raises(ValidationError):
        await ListEvents(uow_factory=_factory(uow)).execute(limit=limit, offset=offset)


async def test_list_filters_by_severity_and_source(uow: FakeUnitOfWorkFactory) -> None:
    await ingest(uow, external_id="evt-high", severity="high")
    await ingest(uow, external_id="evt-low", severity="low")
    await ingest(uow, external_id="evt-other", severity="high", source="cloudtrail")

    high = await ListEvents(uow_factory=_factory(uow)).execute(severity="high")
    assert high.total == 2
    assert {event.external_id for event in high.items} == {"evt-high", "evt-other"}

    guardduty = await ListEvents(uow_factory=_factory(uow)).execute(source=" guardduty ")
    assert guardduty.total == 2

    both = await ListEvents(uow_factory=_factory(uow)).execute(severity="high", source="cloudtrail")
    assert both.total == 1
    assert both.items[0].external_id == "evt-other"

    unfiltered = await ListEvents(uow_factory=_factory(uow)).execute()
    assert unfiltered.total == 3


async def test_list_rejects_a_blank_source_filter(uow: FakeUnitOfWorkFactory) -> None:
    with pytest.raises(ValidationError):
        await ListEvents(uow_factory=_factory(uow)).execute(source="   ")


async def test_list_searches_title_summary_and_external_id(
    uow: FakeUnitOfWorkFactory,
) -> None:
    await ingest(uow, external_id="evt-needle-1", title="Console login without MFA")
    await ingest(
        uow,
        external_id="evt-2",
        title="Routine probe",
        summary="The needle hides in the summary",
    )
    await ingest(uow, external_id="evt-3", title="Unrelated finding")

    by_title = await ListEvents(uow_factory=_factory(uow)).execute(q="console")
    by_summary = await ListEvents(uow_factory=_factory(uow)).execute(q="NEEDLE")
    by_external = await ListEvents(uow_factory=_factory(uow)).execute(q="evt-needle")
    no_match = await ListEvents(uow_factory=_factory(uow)).execute(q="zzzz")

    assert [event.external_id for event in by_title.items] == ["evt-needle-1"]
    assert {event.external_id for event in by_summary.items} == {"evt-needle-1", "evt-2"}
    assert [event.external_id for event in by_external.items] == ["evt-needle-1"]
    assert no_match.total == 0
    # A blank search box is "no filter", not an error.
    blank = await ListEvents(uow_factory=_factory(uow)).execute(q="   ")
    assert blank.total == 3
