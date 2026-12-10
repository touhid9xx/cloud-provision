"""Ports: the contracts the application layer depends on.

Every port here is a ``typing.Protocol``. Application code depends only on
these shapes; concrete adapters live in ``backend/infrastructure`` and are
wired in ``backend/composition``. Nothing in this module may import a
framework, a database, a broker or any vendor SDK.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import TracebackType
from typing import Literal, Protocol


# --------------------------------------------------------------------------------------
# Repository ports. The B1 skeleton is intentionally empty: the query and command
# methods arrive with the entities in stages B2/B3/B4/B14.
# --------------------------------------------------------------------------------------
class EventRepositoryPort(Protocol):
    """Persistence contract for security events."""


class FindingRepositoryPort(Protocol):
    """Persistence contract for findings."""


class EnrichmentRepositoryPort(Protocol):
    """Persistence contract for enrichment results."""


class TriageRepositoryPort(Protocol):
    """Persistence contract for triage decisions."""


class EscalationRepositoryPort(Protocol):
    """Persistence contract for escalations."""


class AuditRepositoryPort(Protocol):
    """Persistence contract for the append-only audit log."""


class UserRepositoryPort(Protocol):
    """Persistence contract for users."""


class OutboxRepositoryPort(Protocol):
    """Persistence contract for the transactional outbox."""


class ProvisioningRepositoryPort(Protocol):
    """Persistence contract for provisioning requests."""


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
