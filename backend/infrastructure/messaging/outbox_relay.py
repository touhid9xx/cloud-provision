"""The outbox relay: pending rows become Kafka messages, at-least-once.

Each cycle fetches one due batch in a short read transaction, then delivers
message by message - publish first, *then* record the outcome in its own
transaction. If the process dies between the broker accepting a message and
the save committing, the next cycle republishes it: duplicates are possible,
losses are not, and consumers dedup on the event id they already carry.

A message that exhausts its attempts is marked ``dead`` and copied to the DLQ
topic (best effort - the dead row itself remains the durable record).
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from typing import Protocol

import structlog
from aiokafka import AIOKafkaProducer

from backend.application.ports import UnitOfWorkFactory
from backend.domain.outbox import OutboxMessage

logger = structlog.stdlib.get_logger()


class OutboxProducer(Protocol):
    """The slice of a Kafka producer the relay needs."""

    async def start(self) -> None:
        """Connect (no-op for test doubles)."""

    async def stop(self) -> None:
        """Disconnect (no-op for test doubles)."""

    async def send(self, topic: str, value: bytes, key: str | None) -> None:
        """Publish one message, raising if the broker does not accept it."""


class AiokafkaOutboxProducer:
    """``OutboxProducer`` over a real ``AIOKafkaProducer``."""

    def __init__(self, *, bootstrap_servers: str) -> None:
        self._producer = AIOKafkaProducer(bootstrap_servers=bootstrap_servers)

    async def start(self) -> None:
        await self._producer.start()

    async def stop(self) -> None:
        await self._producer.stop()

    async def send(self, topic: str, value: bytes, key: str | None) -> None:
        await self._producer.send_and_wait(topic, value=value, key=key.encode() if key else None)


class OutboxRelay:
    """Poll the outbox and publish due messages."""

    def __init__(
        self,
        *,
        uow_factory: UnitOfWorkFactory,
        producer: OutboxProducer,
        batch_size: int,
        interval_seconds: float,
        max_attempts: int,
        dlq_topic: str,
    ) -> None:
        self._uow_factory = uow_factory
        self._producer = producer
        self._batch_size = batch_size
        self._interval_seconds = interval_seconds
        self._max_attempts = max_attempts
        self._dlq_topic = dlq_topic

    async def relay_once(self, *, now: datetime | None = None) -> int:
        """Handle one due batch. Returns how many messages were attempted."""
        moment = now if now is not None else datetime.now(UTC)
        async with self._uow_factory() as uow:
            due = await uow.outbox.fetch_due(now=moment, limit=self._batch_size)
        for message in due:
            await self._deliver(message, moment)
        return len(due)

    async def run_forever(self) -> None:
        """Publish until cancelled: drain eagerly, otherwise poll on the interval."""
        await self._producer.start()
        try:
            while True:
                handled = await self.relay_once()
                if handled == 0:
                    await asyncio.sleep(self._interval_seconds)
        finally:
            await self._producer.stop()

    async def _deliver(self, message: OutboxMessage, now: datetime) -> None:
        try:
            await self._producer.send(
                message.topic,
                json.dumps(dict(message.payload)).encode("utf-8"),
                message.partition_key,
            )
        except Exception as exc:  # the broker is the failure domain; record and move on
            error = f"{type(exc).__name__}: {exc}"
            updated = message.register_failure(error, now=now, max_attempts=self._max_attempts)
            if updated.status == "dead":
                await self._send_to_dlq(updated)
            await self._save(updated)
            logger.warning(
                "outbox_delivery_failed",
                message_id=str(message.id),
                topic=message.topic,
                attempts=updated.attempts,
                status=updated.status,
                error=error,
            )
            return
        await self._save(message.mark_published(now))
        logger.info(
            "outbox_published",
            message_id=str(message.id),
            topic=message.topic,
            partition_key=message.partition_key,
        )

    async def _send_to_dlq(self, message: OutboxMessage) -> None:
        """Best-effort copy of a dead letter; the dead row is the durable record."""
        try:
            await self._producer.send(
                self._dlq_topic,
                json.dumps(
                    {
                        "message_id": str(message.id),
                        "topic": message.topic,
                        "partition_key": message.partition_key,
                        "payload": dict(message.payload),
                        "error": message.last_error,
                        "attempts": message.attempts,
                    }
                ).encode("utf-8"),
                message.partition_key,
            )
            logger.warning(
                "outbox_dead_lettered",
                message_id=str(message.id),
                dlq_topic=self._dlq_topic,
            )
        except Exception as exc:  # losing the DLQ copy must not lose the dead row
            logger.error(
                "outbox_dlq_failed",
                message_id=str(message.id),
                error=f"{type(exc).__name__}: {exc}",
            )

    async def _save(self, message: OutboxMessage) -> None:
        async with self._uow_factory() as uow:
            await uow.outbox.save(message)
            await uow.commit()
