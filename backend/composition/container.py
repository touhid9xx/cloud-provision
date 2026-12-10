"""Composition root: the only place where concrete adapters are constructed.

``build_container`` creates the engine, the session factory, the Unit of Work
factory and the dependency health probes, and returns them in one frozen
``Container``. Everything else receives its dependencies; no other module
builds infrastructure.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from backend.application.ports import (
    HealthPort,
    LlmAdapterPort,
    PasswordHasherPort,
    TerraformExecutorPort,
    TokenServicePort,
    UnitOfWorkFactory,
)
from backend.core.config import Settings
from backend.core.encryption import configure_encryption
from backend.infrastructure.external.health_probes import DependencyHealth
from backend.infrastructure.llm.adapters import build_llm_adapter as _build_adapter
from backend.infrastructure.provisioning.terraform_executor import TerraformExecutor
from backend.infrastructure.security.auth_service import Argon2PasswordHasher, JwtTokenService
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
    password_hasher: PasswordHasherPort
    token_service: TokenServicePort
    terraform_executor: TerraformExecutorPort
    llm: LlmAdapterPort


def build_security(settings: Settings) -> tuple[PasswordHasherPort, TokenServicePort]:
    """The password and token adapters, built from settings.

    Shared by the production container and the test container so both hash and
    sign exactly the same way, with the same lifetimes.
    """
    return Argon2PasswordHasher(), JwtTokenService(
        secret=settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
        access_ttl=timedelta(minutes=settings.JWT_ACCESS_TOKEN_TTL_MINUTES),
        refresh_ttl=timedelta(days=settings.JWT_REFRESH_TOKEN_TTL_DAYS),
    )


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
    password_hasher, token_service = build_security(settings)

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
            llm_base_url=settings.LLM_BASE_URL,
            llm_api_token=settings.OPENCODE_API_TOKEN,
            llm_model=settings.LLM_MODEL,
        ),
        password_hasher=password_hasher,
        token_service=token_service,
        terraform_executor=build_terraform_executor(settings),
        llm=build_llm_adapter(settings),
    )


def build_llm_adapter(settings: Settings) -> LlmAdapterPort:
    """The LLM adapter selected by settings (shared with the test container)."""
    return _build_adapter(
        adapter=settings.LLM_ADAPTER,
        base_url=settings.LLM_BASE_URL,
        api_token=settings.OPENCODE_API_TOKEN,
        model=settings.LLM_MODEL,
    )


def build_terraform_executor(settings: Settings) -> TerraformExecutor:
    """The Terraform adapter, built from settings (shared with the test container)."""
    return TerraformExecutor(
        binary=settings.TERRAFORM_BINARY,
        floci_endpoint=settings.FLOCI_ENDPOINT,
        timeout_seconds=settings.PROVISIONING_TERRAFORM_TIMEOUT_SECONDS,
    )


async def dispose_container(container: Container) -> None:
    """Release everything the container holds. Later stages add Kafka flush and outbox draining."""
    await container.engine.dispose()
