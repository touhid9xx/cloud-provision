"""EnrichmentConsumer.handle_message: enrich once, drop junk, never raise."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from backend.application.ports import UnitOfWorkFactory
from backend.application.use_cases.enrichment import EnrichEvent
from backend.application.use_cases.events import IngestEvent
from backend.infrastructure.messaging.enrichment_consumer import EnrichmentConsumer
from backend.tests.fakes import FakeUnitOfWorkFactory

TENANT = UUID("00000000-0000-0000-0000-000000000001")


@pytest.fixture
def uow() -> FakeUnitOfWorkFactory:
    return FakeUnitOfWorkFactory()


def make_consumer(uow: FakeUnitOfWorkFactory) -> EnrichmentConsumer:
    return EnrichmentConsumer(
        bootstrap_servers="unused:9092",
        topic="security.events.received",
        group_id="test-group",
        enrich=EnrichEvent(uow_factory=cast(UnitOfWorkFactory, uow)),
    )


async def seed_event(uow: FakeUnitOfWorkFactory) -> UUID:
    result = await IngestEvent(uow_factory=cast(UnitOfWorkFactory, uow)).execute(
        tenant_id=TENANT,
        source="guardduty",
        external_id="evt-consumer-1",
        event_type="unauthorized_api_call",
        severity="high",
        title="Console login without MFA",
        occurred_at=datetime.now(UTC) - timedelta(minutes=5),
        payload={"mfa_present": False, "failed_attempts": 9},
    )
    return result.event.id


def message_for(event_id: UUID) -> bytes:
    body: dict[str, Any] = {"event_id": str(event_id), "source": "guardduty"}
    return json.dumps(body).encode("utf-8")


async def test_a_notification_enriches_the_event(uow: FakeUnitOfWorkFactory) -> None:
    event_id = await seed_event(uow)

    assert await make_consumer(uow).handle_message(message_for(event_id)) is True
    assert len(uow.repos.enrichments.items) == 1
    assert len(uow.repos.findings.items) == 1


async def test_a_redelivery_does_not_re_enrich(uow: FakeUnitOfWorkFactory) -> None:
    event_id = await seed_event(uow)
    consumer = make_consumer(uow)

    assert await consumer.handle_message(message_for(event_id)) is True
    assert await consumer.handle_message(message_for(event_id)) is False
    assert len(uow.repos.enrichments.items) == 1


async def test_garbage_and_unknown_events_are_dropped(uow: FakeUnitOfWorkFactory) -> None:
    consumer = make_consumer(uow)

    assert await consumer.handle_message(b"not json") is False
    assert await consumer.handle_message(b"{}") is False
    assert await consumer.handle_message(message_for(uuid4())) is False
    assert uow.repos.enrichments.items == []
