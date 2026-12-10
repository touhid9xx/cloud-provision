"""OutboxRelay over fakes: publish-then-record, retries, dead letters.

The fake producer records every send and can be told to fail for chosen
topics, which is exactly the seam the relay's failure handling needs.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest

from backend.application.ports import UnitOfWorkFactory
from backend.domain.outbox import OutboxMessage
from backend.infrastructure.messaging.outbox_relay import OutboxRelay
from backend.tests.fakes import FakeUnitOfWorkFactory

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
DLQ = "outbox.dlq"


class FakeProducer:
    def __init__(self) -> None:
        self.sent: list[tuple[str, bytes, str | None]] = []
        self.failing_topics: set[str] = set()
        self.started = False
        self.stopped = False

    async def start(self) -> None:
        self.started = True

    async def stop(self) -> None:
        self.stopped = True

    async def send(self, topic: str, value: bytes, key: str | None) -> None:
        if topic in self.failing_topics:
            raise RuntimeError("broker unavailable")
        self.sent.append((topic, value, key))


@pytest.fixture
def uow() -> FakeUnitOfWorkFactory:
    return FakeUnitOfWorkFactory()


def make_relay(
    uow: FakeUnitOfWorkFactory, producer: FakeProducer, **overrides: object
) -> OutboxRelay:
    params: dict[str, object] = {
        "batch_size": 10,
        "interval_seconds": 2.0,
        "max_attempts": 3,
        "dlq_topic": DLQ,
    }
    params.update(overrides)
    return OutboxRelay(
        uow_factory=cast(UnitOfWorkFactory, uow),
        producer=producer,
        **params,  # type: ignore[arg-type]
    )


async def seed(uow: FakeUnitOfWorkFactory, **overrides: object) -> OutboxMessage:
    fields: dict[str, object] = {
        "topic": "security.events.received",
        "partition_key": "guardduty",
        "payload": {"event_id": "evt-1"},
        "now": NOW,
    }
    fields.update(overrides)
    message = OutboxMessage.create(**fields)  # type: ignore[arg-type]
    await uow.repos.outbox.add(message)
    return message


async def test_a_due_message_is_published_and_marked(uow: FakeUnitOfWorkFactory) -> None:
    producer = FakeProducer()
    message = await seed(uow)

    handled = await make_relay(uow, producer).relay_once(now=NOW)

    assert handled == 1
    topic, value, key = producer.sent[0]
    assert topic == "security.events.received"
    assert key == "guardduty"
    assert json.loads(value) == {"event_id": "evt-1"}
    stored = uow.repos.outbox.items[0]
    assert stored.id == message.id
    assert stored.status == "published"
    assert stored.published_at == NOW


async def test_a_broker_failure_backs_off_and_retries_later(uow: FakeUnitOfWorkFactory) -> None:
    producer = FakeProducer()
    producer.failing_topics.add("security.events.received")
    await seed(uow)
    relay = make_relay(uow, producer)

    assert await relay.relay_once(now=NOW) == 1
    stored = uow.repos.outbox.items[0]
    assert stored.status == "pending"
    assert stored.attempts == 1
    assert stored.last_error is not None
    assert "broker unavailable" in stored.last_error
    assert stored.available_at > NOW

    # Not due again at the same instant: no second send is attempted.
    assert await relay.relay_once(now=NOW) == 0
    assert producer.sent == []


async def test_exhausting_attempts_dead_letters_the_message(uow: FakeUnitOfWorkFactory) -> None:
    producer = FakeProducer()
    producer.failing_topics.add("security.events.received")
    await seed(uow)
    relay = make_relay(uow, producer, max_attempts=1)

    assert await relay.relay_once(now=NOW) == 1

    stored = uow.repos.outbox.items[0]
    assert stored.status == "dead"
    dlq_sends = [send for send in producer.sent if send[0] == DLQ]
    assert len(dlq_sends) == 1
    dead_payload = json.loads(dlq_sends[0][1])
    assert dead_payload["topic"] == "security.events.received"
    assert dead_payload["payload"] == {"event_id": "evt-1"}
    # Terminal: never attempted again.
    assert await relay.relay_once(now=NOW + timedelta(hours=1)) == 0


async def test_a_future_message_is_not_touched(uow: FakeUnitOfWorkFactory) -> None:
    producer = FakeProducer()
    await seed(uow, available_at=NOW + timedelta(minutes=5))

    assert await make_relay(uow, producer).relay_once(now=NOW) == 0
    assert producer.sent == []
    assert uow.repos.outbox.items[0].status == "pending"
