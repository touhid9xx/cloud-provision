"""The Unit of Work over a SQLAlchemy ``AsyncSession``.

Owns exactly one session and one transaction. The concrete repositories are
bound to that session when the Unit of Work is entered. They never commit,
never roll back and never open a session of their own: the commit point
belongs to the use case, and any exception rolls everything back.
"""

from __future__ import annotations

from types import TracebackType

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.application.ports import (
    AuditRepositoryPort,
    EnrichmentRepositoryPort,
    EscalationRepositoryPort,
    EventRepositoryPort,
    FindingRepositoryPort,
    OutboxRepositoryPort,
    ProvisioningRepositoryPort,
    TriageRepositoryPort,
    UserRepositoryPort,
)
from backend.infrastructure.repositories.sqlalchemy_audit_repository import (
    SqlAlchemyAuditRepository,
)
from backend.infrastructure.repositories.sqlalchemy_enrichment_repository import (
    SqlAlchemyEnrichmentRepository,
)
from backend.infrastructure.repositories.sqlalchemy_escalation_repository import (
    SqlAlchemyEscalationRepository,
)
from backend.infrastructure.repositories.sqlalchemy_event_repository import (
    SqlAlchemyEventRepository,
)
from backend.infrastructure.repositories.sqlalchemy_finding_repository import (
    SqlAlchemyFindingRepository,
)
from backend.infrastructure.repositories.sqlalchemy_outbox_repository import (
    SqlAlchemyOutboxRepository,
)
from backend.infrastructure.repositories.sqlalchemy_provisioning_repository import (
    SqlAlchemyProvisioningRepository,
)
from backend.infrastructure.repositories.sqlalchemy_triage_repository import (
    SqlAlchemyTriageRepository,
)
from backend.infrastructure.repositories.sqlalchemy_user_repository import (
    SqlAlchemyUserRepository,
)


class SqlAlchemyUnitOfWork:
    """One transaction. Use only inside ``async with uow_factory() as uow:``."""

    events: EventRepositoryPort
    findings: FindingRepositoryPort
    enrichments: EnrichmentRepositoryPort
    triage: TriageRepositoryPort
    escalations: EscalationRepositoryPort
    audit: AuditRepositoryPort
    users: UserRepositoryPort
    outbox: OutboxRepositoryPort
    provisioning: ProvisioningRepositoryPort

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session: AsyncSession | None = None

    @property
    def session(self) -> AsyncSession:
        """The transaction's session. Available between ``__aenter__`` and ``__aexit__``."""
        if self._session is None:
            raise RuntimeError("Unit of Work is not open: use it inside `async with`")
        return self._session

    async def __aenter__(self) -> SqlAlchemyUnitOfWork:
        if self._session is not None:
            raise RuntimeError("Unit of Work is already open")
        session = self._session_factory()
        self._session = session
        self.events = SqlAlchemyEventRepository(session)
        self.findings = SqlAlchemyFindingRepository(session)
        self.enrichments = SqlAlchemyEnrichmentRepository(session)
        self.triage = SqlAlchemyTriageRepository(session)
        self.escalations = SqlAlchemyEscalationRepository(session)
        self.audit = SqlAlchemyAuditRepository(session)
        self.users = SqlAlchemyUserRepository(session)
        self.outbox = SqlAlchemyOutboxRepository(session)
        self.provisioning = SqlAlchemyProvisioningRepository(session)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try:
            if exc_type is not None:
                await self.rollback()
        finally:
            if self._session is not None:
                await self._session.close()
                self._session = None

    async def commit(self) -> None:
        """The single commit point. Called by the use case, never by a repository."""
        await self.session.commit()

    async def rollback(self) -> None:
        await self.session.rollback()


class SqlAlchemyUnitOfWorkFactory:
    """Creates one fresh Unit of Work per call, all bound to the same session factory."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    def __call__(self) -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(self._session_factory)
