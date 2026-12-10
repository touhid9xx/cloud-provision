"""Messaging adapters: consumers that feed use cases from the event backbone."""

from backend.infrastructure.messaging.kafka_event_consumer import KafkaEventConsumer

__all__ = ["KafkaEventConsumer"]
