"""Ports: the contracts the application layer depends on.

Every port here is a ``typing.Protocol``. Application code depends only on
these shapes; concrete adapters live in ``backend/infrastructure`` and are
wired in ``backend/composition``. Nothing in this module may import a
framework, a database, a broker or any vendor SDK.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from types import TracebackType
from typing import Literal, Protocol
from uuid import UUID

from backend.domain.audit import AuditEntry
from backend.domain.enrichment import Enrichment
from backend.domain.escalation import Escalation, EscalationStatus
from backend.domain.event import SecurityEvent, Severity
from backend.domain.finding import Finding, FindingStatus
from backend.domain.outbox import OutboxMessage
from backend.domain.provisioning import ProvisioningRequest, RequestStatus
from backend.domain.user import Role, User


# --------------------------------------------------------------------------------------
# Repository ports. The remaining B1 placeholders (findings, enrichments, triage,
# escalations, audit, outbox, provisioning) gain their methods with their stages.
# --------------------------------------------------------------------------------------
class EventRepositoryPort(Protocol):
    """Persistence contract for security events.

    ``by_dedup_key`` is the ingestion idempotency read: the ingest use case
    checks it before writing, and the ``events`` table's unique constraint on
    the same key is the backstop for racing producers.
    """

    async def add(self, event: SecurityEvent) -> None:
        """Stage a new event for the Unit of Work to commit."""

    async def by_id(self, event_id: UUID) -> SecurityEvent | None:
        """The event with this id, or ``None``."""

    async def by_dedup_key(
        self, *, tenant_id: UUID, source: str, external_id: str
    ) -> SecurityEvent | None:
        """The already-stored event for a dedup key, or ``None``."""

    async def update(self, event: SecurityEvent) -> None:
        """Persist the current state of an event that already exists."""

    async def list_recent(
        self,
        *,
        limit: int,
        offset: int,
        severity: Severity | None = None,
        source: str | None = None,
        q: str | None = None,
    ) -> list[SecurityEvent]:
        """Newest events first (by when they occurred), one page, optionally filtered.

        ``q`` is a case-insensitive substring matched against the title,
        summary and external id (the portal search box).
        """

    async def count(
        self,
        *,
        severity: Severity | None = None,
        source: str | None = None,
        q: str | None = None,
    ) -> int:
        """How many events match the optional filters (all events when unset)."""


class FindingRepositoryPort(Protocol):
    """Persistence contract for findings (potential incidents)."""

    async def add(self, finding: Finding) -> None:
        """Stage a new finding for the Unit of Work to commit."""

    async def by_id(self, finding_id: UUID) -> Finding | None:
        """The finding with this id, or ``None``."""

    async def by_event(self, event_id: UUID) -> Finding | None:
        """The finding derived from one event, or ``None`` when none was warranted."""

    async def list_by_status(
        self,
        *,
        status: FindingStatus,
        limit: int,
        offset: int,
        q: str | None = None,
    ) -> list[Finding]:
        """Findings in one status, newest first; ``q`` searches title/description."""

    async def count_by_status(self, *, status: FindingStatus, q: str | None = None) -> int:
        """How many findings hold a status (and match ``q`` when given)."""

    async def update(self, finding: Finding) -> None:
        """Persist the current state of a finding that already exists."""


class EnrichmentRepositoryPort(Protocol):
    """Persistence contract for enrichment results (one per event)."""

    async def add(self, enrichment: Enrichment) -> None:
        """Stage a new enrichment for the Unit of Work to commit."""

    async def by_event(self, event_id: UUID) -> Enrichment | None:
        """The enrichment stored for an event, or ``None`` if not enriched yet."""


class TriageRepositoryPort(Protocol):
    """Persistence contract for triage decisions."""


class EscalationRepositoryPort(Protocol):
    """Persistence contract for escalations."""

    async def add(self, escalation: Escalation) -> None:
        """Stage a new escalation for the Unit of Work to commit."""

    async def by_id(self, escalation_id: UUID) -> Escalation | None:
        """The escalation with this id, or ``None``."""

    async def list_by_status(
        self,
        *,
        status: EscalationStatus,
        limit: int,
        offset: int,
        finding_id: UUID | None = None,
    ) -> list[Escalation]:
        """Escalations in one status, newest first, optionally scoped to one finding."""

    async def count_by_status(
        self, *, status: EscalationStatus, finding_id: UUID | None = None
    ) -> int:
        """How many escalations hold a status (scoped to one finding when given)."""

    async def update(self, escalation: Escalation) -> None:
        """Persist the current state of an escalation that already exists."""


class AuditRepositoryPort(Protocol):
    """Persistence contract for the append-only audit log (no update/delete)."""

    async def add(self, entry: AuditEntry) -> None:
        """Stage a new audit entry for the Unit of Work to commit."""

    async def list_recent(self, *, limit: int, offset: int) -> list[AuditEntry]:
        """Newest entries first, one page."""

    async def count(self) -> int:
        """How many entries exist in total."""


class UserRepositoryPort(Protocol):
    """Persistence contract for users.

    An account's current refresh-token state lives on the same row, which is
    why the read methods are paired with ``update`` rather than a dedicated
    token store.
    """

    async def add(self, user: User) -> None:
        """Stage a new account for the Unit of Work to commit."""

    async def by_email(self, email: str) -> User | None:
        """The account owning the (already normalised) ``email``, or ``None``."""

    async def by_id(self, user_id: UUID) -> User | None:
        """The account with this id, or ``None``."""

    async def update(self, user: User) -> None:
        """Persist the current state of an account that already exists."""

    async def count(self) -> int:
        """How many accounts exist. Zero means the installation is uninitialised."""

    async def all(self) -> list[User]:
        """Every account."""


class OutboxRepositoryPort(Protocol):
    """Persistence contract for the transactional outbox.

    Writers call ``add`` inside their own Unit of Work, so the message commits
    atomically with the business write. The relay calls ``fetch_due``/``save``
    in short transactions of its own, after the broker has accepted a message.
    """

    async def add(self, message: OutboxMessage) -> None:
        """Stage a new outbox message for the Unit of Work to commit."""

    async def fetch_due(self, *, now: datetime, limit: int) -> list[OutboxMessage]:
        """Pending messages whose backoff has elapsed, oldest first."""

    async def save(self, message: OutboxMessage) -> None:
        """Persist the new state of a message the relay has handled."""


class ProvisioningRepositoryPort(Protocol):
    """Persistence contract for provisioning requests."""

    async def add(self, request: ProvisioningRequest) -> None:
        """Stage a new request for the Unit of Work to commit."""

    async def by_id(self, request_id: UUID) -> ProvisioningRequest | None:
        """The request with this id, or ``None``."""

    async def list_by_status(
        self,
        *,
        status: RequestStatus,
        limit: int,
        offset: int,
        q: str | None = None,
    ) -> list[ProvisioningRequest]:
        """Requests in one status, newest first; ``q`` searches name/type/region."""

    async def count_by_status(self, *, status: RequestStatus, q: str | None = None) -> int:
        """How many requests hold a status (and match ``q`` when given)."""

    async def update(self, request: ProvisioningRequest) -> None:
        """Persist the current state of a request that already exists."""


class UnitOfWork(Protocol):
    """One database transaction.

    A use case opens exactly one Unit of Work, reads and writes through its
    repositories, and commits exactly once. Repositories never commit; if the
    use case raises, ``__aexit__`` rolls back.
    """

    events: EventRepositoryPort
    findings: FindingRepositoryPort
    enrichments: EnrichmentRepositoryPort
    triage: TriageRepositoryPort
    escalations: EscalationRepositoryPort
    audit: AuditRepositoryPort
    users: UserRepositoryPort
    outbox: OutboxRepositoryPort
    provisioning: ProvisioningRepositoryPort

    async def __aenter__(self) -> UnitOfWork: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...


class UnitOfWorkFactory(Protocol):
    """Creates one Unit of Work per use case invocation. The only thing a write use case takes."""

    def __call__(self) -> UnitOfWork: ...


# --------------------------------------------------------------------------------------
# Authentication ports. The application depends on these shapes; the Argon2id and
# JWT adapters live in infrastructure and are constructed in composition.
# --------------------------------------------------------------------------------------
TokenKind = Literal["access", "refresh"]


@dataclass(frozen=True)
class TokenClaims:
    """What the application reads out of a decoded token."""

    user_id: UUID
    kind: TokenKind
    role: Role | None
    jti: UUID | None
    expires_at: datetime


class PasswordHasherPort(Protocol):
    """Hashes and verifies passwords. Production uses Argon2id."""

    def hash(self, password: str) -> str:
        """A salted, one-way hash of ``password``."""

    def verify(self, password: str, hashed: str) -> bool:
        """True only when ``password`` produced ``hashed``."""

    def dummy_hash(self) -> str:
        """A hash of a password nobody has.

        Login verifies against it when no account matches, so an unknown
        address costs the same time as a wrong password and response times do
        not disclose which addresses are registered.
        """


class TerraformExecutorPort(Protocol):
    """Runs Terraform for one approved provisioning request.

    Implementations live in infrastructure and shell out to the terraform
    binary; the application only sees plan/apply outcomes. ``plan`` is a
    dry run; ``apply`` performs the change. Both raise the domain
    ``TerraformExecutionError`` on failure (missing binary, unsupported
    module, non-zero exit, timeout).
    """

    async def plan(self, request: ProvisioningRequest) -> str:
        """Dry-run the request and return the plan output."""

    async def apply(self, request: ProvisioningRequest) -> str:
        """Execute the request and return the apply output."""


class LlmAdapterPort(Protocol):
    """Advisory LLM completion behind one method (B9).

    Advisory means optional: callers treat ``AdvisoryUnavailableError`` as
    "no suggestion today", never as a pipeline failure. Implementations:
    OpenCode (real), Fake (deterministic tests), Disabled (raises).
    """

    @property
    def model_name(self) -> str:
        """The model identifier reported back to callers."""

    async def complete(self, prompt: str, *, system: str | None = None) -> str:
        """Return a completion for ``prompt`` or raise AdvisoryUnavailableError."""


class TokenServicePort(Protocol):
    """Issues and decodes the portal's two token kinds.

    :raises backend.domain.exceptions.TokenInvalidError: on an unusable token.
    :raises backend.domain.exceptions.TokenExpiredError: once ``exp`` has passed.
    """

    @property
    def access_ttl(self) -> timedelta:
        """Lifetime of an access token."""

    @property
    def refresh_ttl(self) -> timedelta:
        """Lifetime of a refresh token."""

    def issue_access(self, user_id: UUID, role: Role) -> str:
        """Sign an access token carrying the account's role."""

    def issue_refresh(self, user_id: UUID, jti: UUID) -> str:
        """Sign a refresh token with the id the account stores for revocation."""

    def decode(self, token: str) -> TokenClaims:
        """Verify ``token`` and return its claims."""


# --------------------------------------------------------------------------------------
# Non-transactional ports.
# --------------------------------------------------------------------------------------
class MetricsPort(Protocol):
    """Process metrics. ``name`` is the exact Prometheus metric name; adapters reject unknown names."""

    def increment(
        self, name: str, labels: Mapping[str, str] | None = None, amount: float = 1.0
    ) -> None: ...

    def observe(self, name: str, value: float, labels: Mapping[str, str] | None = None) -> None: ...

    def set_gauge(
        self, name: str, value: float, labels: Mapping[str, str] | None = None
    ) -> None: ...


class CachePort(Protocol):
    """Namespaced, TTL-bound read-through cache. Values are strings (usually JSON)."""

    async def get(self, key: str) -> str | None: ...

    async def set(self, key: str, value: str, *, ttl_seconds: int) -> None: ...

    async def delete(self, key: str) -> None: ...


HealthStatus = Literal["ok", "degraded", "disabled"]


@dataclass(frozen=True)
class ComponentHealth:
    """Result of probing one external dependency."""

    component: str
    status: HealthStatus
    detail: str | None = None
    latency_ms: float = 0.0


class HealthPort(Protocol):
    """Dependency probes behind /readyz and /health/*. Implementations live in infrastructure."""

    async def db(self) -> ComponentHealth: ...

    async def redis(self) -> ComponentHealth: ...

    async def kafka(self) -> ComponentHealth: ...

    async def llm(self) -> ComponentHealth: ...

    async def outbox(self) -> ComponentHealth: ...

    async def floci(self) -> ComponentHealth: ...


class ContainerPort(Protocol):
    """Read-only view of the composition root, as the interface layer consumes it."""

    @property
    def uow_factory(self) -> UnitOfWorkFactory: ...

    @property
    def health(self) -> HealthPort: ...

    @property
    def password_hasher(self) -> PasswordHasherPort: ...

    @property
    def token_service(self) -> TokenServicePort: ...

    @property
    def terraform_executor(self) -> TerraformExecutorPort: ...

    @property
    def llm(self) -> LlmAdapterPort: ...
