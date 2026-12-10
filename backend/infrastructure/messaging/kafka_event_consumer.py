"""Kafka consumer for raw security events.

One job: turn broker messages into stored events through the same
:class:`IngestEvent` use case the HTTP endpoint uses, so dedup rules exist in
exactly one place. Offsets are committed manually *after* handling - including
after dropping a malformed message, so one poison message cannot wedge the
partition. A redelivery after a crash lands on the dedup key and is harmless.
"""

from __future__ import annotations

import json
from datetime import datetime
from uuid import UUID

import structlog
from aiokafka import AIOKafkaConsumer
from pydantic import BaseModel, Field
from pydantic import ValidationError as PydanticValidationError

from backend.application.use_cases.events import IngestEvent
from backend.domain.event import Severity
from backend.domain.exceptions import ValidationError as DomainValidationError

logger = structlog.stdlib.get_logger()


class RawEventMessage(BaseModel):
    """The wire shape producers publish on the events topic."""

    source: str = Field(min_length=1, max_length=128)
    external_id: str = Field(min_length=1, max_length=256)
    event_type: str = Field(min_length=1, max_length=128)
    severity: Severity
    title: str = Field(min_length=1, max_length=512)
    summary: str | None = Field(default=None, max_length=2048)
    occurred_at: datetime
    payload: dict[str, object] = Field(default_factory=dict)


class KafkaEventConsumer:
    """Consume the raw events topic into the ``events`` table."""

    def __init__(
        self,
        *,
        bootstrap_servers: str,
        topic: str,
        group_id: str,
        tenant_id: UUID,
        ingest: IngestEvent,
    ) -> None:
        self._bootstrap_servers = bootstrap_servers
        self._topic = topic
        self._group_id = group_id
        self._tenant_id = tenant_id
        self._ingest = ingest

    async def handle_message(self, raw: bytes) -> bool:
        """Handle one message value. True when a new event was stored.

        Malformed messages are logged and dropped (``False``), never raised:
        the caller commits the offset either way so the partition keeps moving.
        """
        try:
            message = RawEventMessage.model_validate(json.loads(raw.decode("utf-8")))
        except (UnicodeDecodeError, json.JSONDecodeError, PydanticValidationError) as exc:
            logger.warning("event_message_dropped", reason="malformed", error=str(exc))
            return False
        try:
            result = await self._ingest.execute(
                tenant_id=self._tenant_id,
                source=message.source,
                external_id=message.external_id,
                event_type=message.event_type,
                severity=message.severity,
                title=message.title,
                summary=message.summary,
                occurred_at=message.occurred_at,
                payload=message.payload,
            )
        except DomainValidationError as exc:
            logger.warning(
                "event_message_dropped",
                reason="invalid",
                external_id=message.external_id,
                error=str(exc),
            )
            return False
        logger.info(
            "event_ingested" if result.created else "event_duplicate",
            event_id=str(result.event.id),
            source=result.event.source,
            external_id=result.event.external_id,
        )
        return result.created

    async def run_forever(self) -> None:
        """Consume until cancelled (the worker entrypoint handles shutdown)."""
        consumer = AIOKafkaConsumer(
            self._topic,
            bootstrap_servers=self._bootstrap_servers,
            group_id=self._group_id,
            enable_auto_commit=False,
            auto_offset_reset="earliest",
        )
        await consumer.start()
        try:
            async for message in consumer:
                await self.handle_message(message.value)
                await consumer.commit()
        finally:
            await consumer.stop()
