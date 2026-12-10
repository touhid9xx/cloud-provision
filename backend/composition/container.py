"""Composition root: the only place where concrete adapters are constructed.

``build_container`` creates the engine, the session factory, the Unit of Work
factory and the dependency health probes, and returns them in one frozen
``Container``. Everything else receives its dependencies; no other module
builds infrastructure.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from backend.application.ports import HealthPort, UnitOfWorkFactory
from backend.core.config import Settings
from backend.core.encryption import configure_encryption
from backend.infrastructure.external.health_probes import DependencyHealth
from backend.infrastructure.unit_of_work.sqlalchemy_unit_of_work import (
    SqlAlchemyUnitOfWorkFactory,
)


@dataclass(frozen=True)
class Container:
    """The wired object graph. Read-only; built only by ``build_container`` or a test builder.

    Fields are typed with application ports: consumers depend on contracts,
    never on concrete adapters.
    """

    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    uow_factory: UnitOfWorkFactory
    health: HealthPort


def build_container(settings: Settings) -> Container:
    """Wire every concrete adapter the application needs from its settings."""
    configure_encryption(settings.ENCRYPTION_KEY)

    engine = create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=settings.DATABASE_POOL_SIZE,
        max_overflow=settings.DATABASE_MAX_OVERFLOW,
    )
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

    return Container(
        settings=settings,
        engine=engine,
        session_factory=session_factory,
        uow_factory=SqlAlchemyUnitOfWorkFactory(session_factory),
        health=DependencyHealth(
            engine=engine,
            redis_broker_url=settings.REDIS_BROKER_URL,
            redis_cache_url=settings.REDIS_CACHE_URL,
            kafka_bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            floci_endpoint=settings.FLOCI_ENDPOINT,
            llm_adapter=settings.LLM_ADAPTER,
        ),
    )


async def dispose_container(container: Container) -> None:
    """Release everything the container holds. Later stages add Kafka flush and outbox draining."""
    await container.engine.dispose()
