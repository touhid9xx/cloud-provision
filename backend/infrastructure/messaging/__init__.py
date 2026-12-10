"""Messaging adapters: consumers that feed use cases from the event backbone."""

from backend.infrastructure.messaging.enrichment_consumer import EnrichmentConsumer
from backend.infrastructure.messaging.kafka_event_consumer import KafkaEventConsumer
from backend.infrastructure.messaging.outbox_relay import AiokafkaOutboxProducer, OutboxRelay

__all__ = [
    "AiokafkaOutboxProducer",
    "EnrichmentConsumer",
    "KafkaEventConsumer",
    "OutboxRelay",
]
