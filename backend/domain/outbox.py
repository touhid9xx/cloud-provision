"""OutboxMessage: one intent-to-publish, stored in the writer's transaction.

The relay (infrastructure) turns these rows into Kafka messages after commit.
Retries are the domain's business - exponential backoff between attempts and a
terminal ``dead`` state once the attempt budget is spent - so the relay stays
a dumb pump and every consumer of this pattern agrees on the schedule.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from backend.domain.exceptions import ValidationError

OutboxStatus = Literal["pending", "published", "dead"]

#: Every status an outbox row may hold.
STATUSES: tuple[OutboxStatus, ...] = ("pending", "published", "dead")

_MAX_TOPIC_LENGTH = 256
_MAX_PARTITION_KEY_LENGTH = 256
_MAX_ERROR_LENGTH = 1024
_MAX_BACKOFF_SECONDS = 300


def backoff_seconds(attempts: int) -> int:
    """Delay before the next attempt: 2s, 4s, 8s ... capped at five minutes."""
    return min(1 << attempts, _MAX_BACKOFF_SECONDS)


@dataclass(frozen=True, slots=True)
class OutboxMessage:
    """A message awaiting (or finished with) publication."""

    id: UUID
    topic: str
    partition_key: str | None
    payload: Mapping[str, object]
    status: OutboxStatus
    attempts: int
    available_at: datetime
    last_error: str | None
    created_at: datetime
    published_at: datetime | None

    @classmethod
    def create(
        cls,
        *,
        topic: str,
        payload: Mapping[str, object],
        partition_key: str | None = None,
        available_at: datetime | None = None,
        now: datetime | None = None,
    ) -> OutboxMessage:
        """Build a fresh pending message, or raise :class:`ValidationError`."""
        topic_text = topic.strip()
        if not topic_text:
            raise ValidationError("topic must not be empty.")
        if len(topic_text) > _MAX_TOPIC_LENGTH:
            raise ValidationError(f"topic must be at most {_MAX_TOPIC_LENGTH} characters.")
        key_text = partition_key.strip() if partition_key is not None else ""
        if key_text and len(key_text) > _MAX_PARTITION_KEY_LENGTH:
            raise ValidationError(
                f"partition_key must be at most {_MAX_PARTITION_KEY_LENGTH} characters."
            )
        moment = now if now is not None else datetime.now(UTC)
        if moment.utcoffset() is None:
            raise ValidationError("now must carry a timezone offset (use UTC 'Z').")
        available = available_at if available_at is not None else moment
        if available.utcoffset() is None:
            raise ValidationError("available_at must carry a timezone offset (use UTC 'Z').")
        return cls(
            id=uuid4(),
            topic=topic_text,
            partition_key=key_text or None,
            payload=dict(payload),
            status="pending",
            attempts=0,
            available_at=available,
            last_error=None,
            created_at=moment,
            published_at=None,
        )

    def mark_published(self, now: datetime) -> OutboxMessage:
        """Return the message as successfully published at ``now``."""
        return OutboxMessage(
            id=self.id,
            topic=self.topic,
            partition_key=self.partition_key,
            payload=self.payload,
            status="published",
            attempts=self.attempts,
            available_at=self.available_at,
            last_error=self.last_error,
            created_at=self.created_at,
            published_at=now,
        )

    def register_failure(self, error: str, *, now: datetime, max_attempts: int) -> OutboxMessage:
        """Return the message after a failed attempt.

        Attempts are counted from 1; reaching ``max_attempts`` makes the
        message ``dead`` (terminal - the relay copies it to the DLQ topic and
        stops), otherwise it stays ``pending`` with a backoff delay.
        """
        attempts = self.attempts + 1
        dead = attempts >= max_attempts
        return OutboxMessage(
            id=self.id,
            topic=self.topic,
            partition_key=self.partition_key,
            payload=self.payload,
            status="dead" if dead else "pending",
            attempts=attempts,
            available_at=now if dead else now + timedelta(seconds=backoff_seconds(attempts)),
            last_error=error.strip()[:_MAX_ERROR_LENGTH] or None,
            created_at=self.created_at,
            published_at=None,
        )
