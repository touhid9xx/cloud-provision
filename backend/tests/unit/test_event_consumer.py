"""KafkaEventConsumer.handle_message: valid in, duplicate recognised, junk dropped.

No broker needed: handle_message takes the raw message value, which is exactly
the seam the consumer loop feeds it. Drops must never raise - the loop commits
the offset either way, so a poison message cannot wedge the partition.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID

import pytest

from backend.application.ports import UnitOfWorkFactory
from backend.application.use_cases.events import IngestEvent
from backend.infrastructure.messaging.kafka_event_consumer import KafkaEventConsumer
from backend.tests.fakes import FakeUnitOfWorkFactory

TENANT = UUID("00000000-0000-0000-0000-000000000001")


def raw_message(**overrides: object) -> bytes:
    body: dict[str, object] = {
        "source": "guardduty",
        "external_id": "evt-kafka-1",
        "event_type": "unauthorized_api_call",
        "severity": "medium",
        "title": "Token used from a new ASN",
        "occurred_at": (datetime.now(UTC) - timedelta(minutes=1))
        .isoformat()
        .replace("+00:00", "Z"),
        "payload": {"user": "bob"},
    }
    body.update(overrides)
    return json.dumps(body).encode("utf-8")


@pytest.fixture
def uow() -> FakeUnitOfWorkFactory:
    return FakeUnitOfWorkFactory()


def make_consumer(uow: FakeUnitOfWorkFactory) -> KafkaEventConsumer:
    return KafkaEventConsumer(
        bootstrap_servers="unused:9092",
        topic="security.events.raw",
        group_id="test-group",
        tenant_id=TENANT,
        ingest=IngestEvent(uow_factory=cast(UnitOfWorkFactory, uow)),
    )


async def test_a_valid_message_is_ingested(uow: FakeUnitOfWorkFactory) -> None:
    handled = await make_consumer(uow).handle_message(raw_message())

    assert handled is True
    assert await uow.repos.events.count() == 1


async def test_a_redelivered_message_is_a_duplicate(uow: FakeUnitOfWorkFactory) -> None:
    consumer = make_consumer(uow)

    assert await consumer.handle_message(raw_message()) is True
    assert await consumer.handle_message(raw_message()) is False
    assert await uow.repos.events.count() == 1


async def test_garbage_bytes_are_dropped_without_raising(uow: FakeUnitOfWorkFactory) -> None:
    assert await make_consumer(uow).handle_message(b"not json at all") is False
    assert await uow.repos.events.count() == 0


async def test_a_message_missing_fields_is_dropped(uow: FakeUnitOfWorkFactory) -> None:
    assert await make_consumer(uow).handle_message(b"{}") is False
    assert await uow.repos.events.count() == 0


async def test_an_unknown_severity_is_dropped(uow: FakeUnitOfWorkFactory) -> None:
    assert await make_consumer(uow).handle_message(raw_message(severity="catastrophic")) is False
    assert await uow.repos.events.count() == 0


async def test_a_naive_timestamp_is_dropped_by_the_domain(uow: FakeUnitOfWorkFactory) -> None:
    naive = raw_message(occurred_at="2026-12-10T11:00:00")

    assert await make_consumer(uow).handle_message(naive) is False
    assert await uow.repos.events.count() == 0
