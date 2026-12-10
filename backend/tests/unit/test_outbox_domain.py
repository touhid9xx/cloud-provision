"""OutboxMessage lifecycle: publish marking and the failure/backoff schedule."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from backend.domain.exceptions import ValidationError
from backend.domain.outbox import OutboxMessage, backoff_seconds

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def make_message(**overrides: object) -> OutboxMessage:
    fields: dict[str, object] = {
        "topic": "security.events.received",
        "partition_key": "guardduty",
        "payload": {"event_id": "evt-1"},
        "now": NOW,
    }
    fields.update(overrides)
    return OutboxMessage.create(**fields)  # type: ignore[arg-type]


def test_create_starts_pending_and_due_now() -> None:
    message = make_message()

    assert message.status == "pending"
    assert message.attempts == 0
    assert message.available_at == NOW
    assert message.published_at is None
    assert message.last_error is None


def test_a_blank_topic_is_refused() -> None:
    with pytest.raises(ValidationError):
        make_message(topic="   ")


def test_mark_published_records_the_moment() -> None:
    published = make_message().mark_published(NOW + timedelta(seconds=30))

    assert published.status == "published"
    assert published.published_at == NOW + timedelta(seconds=30)


def test_a_failure_counts_the_attempt_and_backs_off() -> None:
    failed = make_message().register_failure("broker down", now=NOW, max_attempts=3)

    assert failed.status == "pending"
    assert failed.attempts == 1
    assert failed.last_error == "broker down"
    assert failed.available_at == NOW + timedelta(seconds=2)


def test_the_attempt_budget_makes_the_message_dead() -> None:
    message = make_message()
    for _ in range(3):
        message = message.register_failure("still down", now=NOW, max_attempts=3)

    assert message.status == "dead"
    assert message.attempts == 3


def test_backoff_grows_and_caps() -> None:
    assert backoff_seconds(1) == 2
    assert backoff_seconds(2) == 4
    assert backoff_seconds(3) == 8
    assert backoff_seconds(30) == 300


def test_long_errors_are_truncated_to_the_column_budget() -> None:
    failed = make_message().register_failure("x" * 5000, now=NOW, max_attempts=3)

    assert failed.last_error is not None
    assert len(failed.last_error) == 1024
