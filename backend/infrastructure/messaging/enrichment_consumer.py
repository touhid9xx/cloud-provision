"""Consumer for stored-event notifications: the enrichment trigger.

The outbox relay publishes ``security.events.received`` after commit; this
consumer turns each notification into an enrichment through the same
:class:`EnrichEvent` use case the manual trigger endpoint uses. Delivery is
at-least-once, so idempotency lives in the use case (already-enriched events
return untouched). Offsets commit manually after handling, drops included.
"""

from __future__ import annotations

import json
from uuid import UUID

import structlog
from aiokafka import AIOKafkaConsumer
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from backend.application.use_cases.enrichment import EnrichEvent
from backend.domain.exceptions import ResourceNotFoundError

logger = structlog.stdlib.get_logger()


class ReceivedMessage(BaseModel):
    """The relay's notification shape (extra producer fields are ignored)."""

    event_id: UUID


class EnrichmentConsumer:
    """Consume received-event notifications into enrichments."""

    def __init__(
        self,
        *,
        bootstrap_servers: str,
        topic: str,
        group_id: str,
        enrich: EnrichEvent,
    ) -> None:
        self._bootstrap_servers = bootstrap_servers
        self._topic = topic
        self._group_id = group_id
        self._enrich = enrich

    async def handle_message(self, raw: bytes) -> bool:
        """Handle one message value. True when a fresh enrichment was stored."""
        try:
            message = ReceivedMessage.model_validate(json.loads(raw.decode("utf-8")))
        except (UnicodeDecodeError, json.JSONDecodeError, PydanticValidationError) as exc:
            logger.warning("enrichment_message_dropped", reason="malformed", error=str(exc))
            return False
        try:
            result = await self._enrich.execute(event_id=message.event_id)
        except ResourceNotFoundError as exc:
            logger.warning(
                "enrichment_message_dropped",
                reason="unknown_event",
                event_id=str(message.event_id),
                error=str(exc),
            )
            return False
        logger.info(
            "event_enriched" if result.created else "event_enrichment_duplicate",
            event_id=str(message.event_id),
            risk_score=result.enrichment.risk_score,
            finding_id=str(result.finding.id) if result.finding else None,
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
