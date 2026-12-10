"""Test object graphs: the real composition pieces over an in-memory database."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from backend.application.ports import HealthPort
from backend.composition.container import Container
from backend.core.config import Settings
from backend.core.encryption import configure_encryption
from backend.infrastructure.external.health_probes import DependencyHealth
from backend.infrastructure.unit_of_work.sqlalchemy_unit_of_work import (
    SqlAlchemyUnitOfWorkFactory,
)

# Nothing listens on loopback port 1, so these fail fast with a refused connection.
UNREACHABLE = "127.0.0.1:1"


def build_sqlite_engine() -> AsyncEngine:
    """In-memory SQLite with a single shared connection, so every session sees the same data."""
    return create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )


def build_test_container(settings: Settings, *, health: HealthPort | None = None) -> Container:
    """A Container with the real Unit of Work over SQLite and either the given
    health probes or real probes pointed at unreachable dependencies."""
    configure_encryption(settings.ENCRYPTION_KEY)
    engine = build_sqlite_engine()
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    if health is None:
        health = DependencyHealth(
            engine=engine,
            redis_broker_url=f"redis://{UNREACHABLE}/1",
            redis_cache_url=f"redis://{UNREACHABLE}/0",
            kafka_bootstrap_servers=UNREACHABLE,
            floci_endpoint=f"http://{UNREACHABLE}",
            llm_adapter=settings.LLM_ADAPTER,
        )
    return Container(
        settings=settings,
        engine=engine,
        session_factory=session_factory,
        uow_factory=SqlAlchemyUnitOfWorkFactory(session_factory),
        health=health,
    )
