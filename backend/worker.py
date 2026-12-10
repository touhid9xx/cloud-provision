"""Ingestion worker entrypoint: ``python -m backend.worker``.

Runs the Kafka event consumer until interrupted. On Windows the selector
event loop is chosen first (psycopg refuses the default Proactor loop, same
as ``python -m backend``); on Linux this is a no-op.
"""

from __future__ import annotations

import asyncio
import contextlib
import sys

from backend.application.use_cases.events import IngestEvent
from backend.composition.container import build_container
from backend.core.config import Settings
from backend.core.logging import configure_logging
from backend.infrastructure.messaging.kafka_event_consumer import KafkaEventConsumer


async def _run() -> None:
    settings = Settings()
    configure_logging(settings.APP_LOG_LEVEL, service="ingestion-worker")
    container = build_container(settings)
    consumer = KafkaEventConsumer(
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        topic=settings.KAFKA_EVENTS_TOPIC,
        group_id=settings.KAFKA_CONSUMER_GROUP_ID,
        tenant_id=settings.TENANT_DEFAULT_ID,
        ingest=IngestEvent(uow_factory=container.uow_factory),
    )
    try:
        await consumer.run_forever()
    finally:
        await container.engine.dispose()


def main() -> None:
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(_run())


if __name__ == "__main__":
    main()
