"""Test object graphs: the real composition pieces over an in-memory database."""

from __future__ import annotations

from typing import Any

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateTable

from backend.application.ports import HealthPort, LlmAdapterPort, TerraformExecutorPort
from backend.composition.container import (
    Container,
    build_llm_adapter,
    build_security,
    build_terraform_executor,
)
from backend.core.config import Settings
from backend.core.encryption import configure_encryption
from backend.infrastructure.external.health_probes import DependencyHealth
from backend.infrastructure.models import Base
from backend.infrastructure.unit_of_work.sqlalchemy_unit_of_work import (
    SqlAlchemyUnitOfWorkFactory,
)

# Nothing listens on loopback port 1, so these fail fast with a refused connection.
UNREACHABLE = "127.0.0.1:1"


def build_sqlite_engine() -> AsyncEngine:
    """In-memory SQLite with a single shared connection, so every session sees the same data.

    The schema is created on connect, which is the only place it can be done:
    the engine is built synchronously while the tests that use it already run
    inside an event loop.
    """
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine.sync_engine, "connect")
    def create_schema(dbapi_connection: Any, _record: Any) -> None:
        """Create every missing table, straight through the DBAPI cursor.

        The listener runs inside the engine's own connect event, where only
        plain DBAPI calls are available - ``create_all`` needs an engine or a
        connection, neither of which exists yet at that point.
        """
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            existing = {row[0] for row in cursor.fetchall()}
            for table in Base.metadata.sorted_tables:
                if table.name not in existing:
                    cursor.execute(str(CreateTable(table).compile(dialect=engine.dialect)))
        finally:
            cursor.close()

    return engine


def build_test_container(
    settings: Settings,
    *,
    health: HealthPort | None = None,
    terraform_executor: TerraformExecutorPort | None = None,
    llm: LlmAdapterPort | None = None,
) -> Container:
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
    hasher, tokens = build_security(settings)
    return Container(
        settings=settings,
        engine=engine,
        session_factory=session_factory,
        uow_factory=SqlAlchemyUnitOfWorkFactory(session_factory),
        health=health,
        password_hasher=hasher,
        token_service=tokens,
        terraform_executor=terraform_executor or build_terraform_executor(settings),
        llm=llm or build_llm_adapter(settings),
    )
