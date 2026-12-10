"""In-memory test doubles. No network, no database, no sleeps."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from types import TracebackType
from typing import Any
from uuid import UUID

from backend.application.ports import ComponentHealth, HealthStatus
from backend.domain.audit import AuditEntry
from backend.domain.enrichment import Enrichment
from backend.domain.escalation import Escalation, EscalationStatus
from backend.domain.event import SecurityEvent, Severity
from backend.domain.exceptions import ResourceNotFoundError
from backend.domain.finding import Finding, FindingStatus
from backend.domain.outbox import OutboxMessage
from backend.domain.provisioning import ProvisioningRequest, RequestStatus
from backend.domain.user import User


class FakeRepository:
    """List-backed stand-in for any repository port."""

    def __init__(self) -> None:
        self.items: list[Any] = []

    def add(self, item: Any) -> None:
        self.items.append(item)

    def find(self, predicate: Callable[[Any], bool]) -> Any | None:
        return next((item for item in self.items if predicate(item)), None)

    def clear(self) -> None:
        self.items.clear()


class FakePasswordHasher:
    """PasswordHasherPort double: an obvious "hash" and an exact comparison.

    Deliberately not real cryptography - unit tests care about the sequence of
    calls, not about Argon2.
    """

    def hash(self, password: str) -> str:
        return f"fake::{password}"

    def verify(self, password: str, hashed: str) -> bool:
        return hashed == f"fake::{password}"

    def dummy_hash(self) -> str:
        return "fake::nobody-has-this-password"


class FakeUserRepository:
    """In-memory UserRepositoryPort. Stores whole accounts, newest last."""

    def __init__(self) -> None:
        self.items: list[User] = []

    async def add(self, user: User) -> None:
        self.items.append(user)

    async def by_email(self, email: str) -> User | None:
        return next((user for user in self.items if user.email == email), None)

    async def by_id(self, user_id: UUID) -> User | None:
        return next((user for user in self.items if user.id == user_id), None)

    async def update(self, user: User) -> None:
        for index, stored in enumerate(self.items):
            if stored.id == user.id:
                self.items[index] = user
                return
        raise ResourceNotFoundError(f"Account {user.id} does not exist.")

    async def count(self) -> int:
        return len(self.items)

    async def all(self) -> list[User]:
        return list(self.items)


class FakeEventRepository:
    """In-memory EventRepositoryPort. Pages newest-first, like the SQL one."""

    def __init__(self) -> None:
        self.items: list[SecurityEvent] = []

    async def add(self, event: SecurityEvent) -> None:
        self.items.append(event)

    async def by_id(self, event_id: UUID) -> SecurityEvent | None:
        return next((event for event in self.items if event.id == event_id), None)

    async def by_dedup_key(
        self, *, tenant_id: UUID, source: str, external_id: str
    ) -> SecurityEvent | None:
        key = (tenant_id, source, external_id)
        return next((event for event in self.items if event.dedup_key() == key), None)

    async def update(self, event: SecurityEvent) -> None:
        for index, stored in enumerate(self.items):
            if stored.id == event.id:
                self.items[index] = event
                return
        raise ResourceNotFoundError(f"Event {event.id} does not exist.")

    async def list_recent(
        self,
        *,
        limit: int,
        offset: int,
        severity: Severity | None = None,
        source: str | None = None,
        q: str | None = None,
    ) -> list[SecurityEvent]:
        matching = [event for event in self.items if _matches(event, severity, source, q)]
        newest = sorted(
            matching, key=lambda event: (event.occurred_at, event.received_at), reverse=True
        )
        return newest[offset : offset + limit]

    async def count(
        self,
        *,
        severity: Severity | None = None,
        source: str | None = None,
        q: str | None = None,
    ) -> int:
        return len([event for event in self.items if _matches(event, severity, source, q)])


def _matches(
    event: SecurityEvent, severity: Severity | None, source: str | None, q: str | None
) -> bool:
    if severity is not None and event.severity != severity:
        return False
    if source is not None and event.source != source:
        return False
    if q:
        needle = q.lower()
        haystacks = (event.title.lower(), (event.summary or "").lower(), event.external_id.lower())
        if not any(needle in haystack for haystack in haystacks):
            return False
    return True


class FakeOutboxRepository:
    """In-memory OutboxRepositoryPort. Due means pending and time reached."""

    def __init__(self) -> None:
        self.items: list[OutboxMessage] = []

    async def add(self, message: OutboxMessage) -> None:
        self.items.append(message)

    async def fetch_due(self, *, now: datetime, limit: int) -> list[OutboxMessage]:
        due = [
            message
            for message in self.items
            if message.status == "pending" and message.available_at <= now
        ]
        due.sort(key=lambda message: message.created_at)
        return due[:limit]

    async def save(self, message: OutboxMessage) -> None:
        for index, stored in enumerate(self.items):
            if stored.id == message.id:
                self.items[index] = message
                return
        raise ResourceNotFoundError(f"Outbox message {message.id} does not exist.")


class FakeEnrichmentRepository:
    """In-memory EnrichmentRepositoryPort (one row per event)."""

    def __init__(self) -> None:
        self.items: list[Enrichment] = []

    async def add(self, enrichment: Enrichment) -> None:
        self.items.append(enrichment)

    async def by_event(self, event_id: UUID) -> Enrichment | None:
        return next((item for item in self.items if item.event_id == event_id), None)


class FakeFindingRepository:
    """In-memory FindingRepositoryPort."""

    def __init__(self) -> None:
        self.items: list[Finding] = []

    async def add(self, finding: Finding) -> None:
        self.items.append(finding)

    async def by_id(self, finding_id: UUID) -> Finding | None:
        return next((item for item in self.items if item.id == finding_id), None)

    async def by_event(self, event_id: UUID) -> Finding | None:
        return next((item for item in self.items if item.event_id == event_id), None)

    async def list_by_status(
        self,
        *,
        status: FindingStatus,
        limit: int,
        offset: int,
        q: str | None = None,
    ) -> list[Finding]:
        matching = [item for item in self.items if _finding_matches(item, status, q)]
        matching.sort(key=lambda item: item.created_at, reverse=True)
        return matching[offset : offset + limit]

    async def count_by_status(self, *, status: FindingStatus, q: str | None = None) -> int:
        return sum(1 for item in self.items if _finding_matches(item, status, q))

    async def update(self, finding: Finding) -> None:
        for index, stored in enumerate(self.items):
            if stored.id == finding.id:
                self.items[index] = finding
                return
        raise ResourceNotFoundError(f"Finding {finding.id} does not exist.")


class FakeAuditRepository:
    """In-memory AuditRepositoryPort (append-only, newest first reads)."""

    def __init__(self) -> None:
        self.items: list[AuditEntry] = []

    async def add(self, entry: AuditEntry) -> None:
        self.items.append(entry)

    async def list_recent(self, *, limit: int, offset: int) -> list[AuditEntry]:
        # Stable sort over reversed insertion order: entries sharing a clock
        # tick (coarse Windows timer) still list latest-action first.
        latest_first = list(reversed(self.items))
        newest = sorted(latest_first, key=lambda entry: entry.created_at, reverse=True)
        return newest[offset : offset + limit]

    async def count(self) -> int:
        return len(self.items)


def _finding_matches(finding: Finding, status: FindingStatus, q: str | None) -> bool:
    if finding.status != status:
        return False
    if q:
        needle = q.lower()
        if needle not in finding.title.lower() and needle not in finding.description.lower():
            return False
    return True


class FakeEscalationRepository:
    """In-memory EscalationRepositoryPort."""

    def __init__(self) -> None:
        self.items: list[Escalation] = []

    async def add(self, escalation: Escalation) -> None:
        self.items.append(escalation)

    async def by_id(self, escalation_id: UUID) -> Escalation | None:
        return next((item for item in self.items if item.id == escalation_id), None)

    async def list_by_status(
        self,
        *,
        status: EscalationStatus,
        limit: int,
        offset: int,
        finding_id: UUID | None = None,
    ) -> list[Escalation]:
        matching = [
            item
            for item in self.items
            if item.status == status and (finding_id is None or item.finding_id == finding_id)
        ]
        matching.sort(key=lambda item: item.created_at, reverse=True)
        return matching[offset : offset + limit]

    async def count_by_status(
        self, *, status: EscalationStatus, finding_id: UUID | None = None
    ) -> int:
        return sum(
            1
            for item in self.items
            if item.status == status and (finding_id is None or item.finding_id == finding_id)
        )

    async def update(self, escalation: Escalation) -> None:
        for index, stored in enumerate(self.items):
            if stored.id == escalation.id:
                self.items[index] = escalation
                return
        raise ResourceNotFoundError(f"Escalation {escalation.id} does not exist.")


class FakeProvisioningRepository:
    """In-memory ProvisioningRepositoryPort."""

    def __init__(self) -> None:
        self.items: list[ProvisioningRequest] = []

    async def add(self, request: ProvisioningRequest) -> None:
        self.items.append(request)

    async def by_id(self, request_id: UUID) -> ProvisioningRequest | None:
        return next((item for item in self.items if item.id == request_id), None)

    async def list_by_status(
        self,
        *,
        status: RequestStatus,
        limit: int,
        offset: int,
        q: str | None = None,
    ) -> list[ProvisioningRequest]:
        matching = [item for item in self.items if _request_matches(item, status, q)]
        matching.sort(key=lambda item: item.created_at, reverse=True)
        return matching[offset : offset + limit]

    async def count_by_status(self, *, status: RequestStatus, q: str | None = None) -> int:
        return sum(1 for item in self.items if _request_matches(item, status, q))

    async def update(self, request: ProvisioningRequest) -> None:
        for index, stored in enumerate(self.items):
            if stored.id == request.id:
                self.items[index] = request
                return
        raise ResourceNotFoundError(f"Provisioning request {request.id} does not exist.")


def _request_matches(request: ProvisioningRequest, status: RequestStatus, q: str | None) -> bool:
    if request.status != status:
        return False
    if q:
        needle = q.lower()
        haystacks = (request.name.lower(), request.resource_type.lower(), request.region.lower())
        if not any(needle in haystack for haystack in haystacks):
            return False
    return True


class FakeRepos:
    """The repository instances every unit from one factory hands out.

    A real database keeps its rows between Units of Work, so the units a
    factory creates share these instances instead of each getting its own.
    """

    def __init__(self) -> None:
        self.events = FakeEventRepository()
        self.findings = FakeFindingRepository()
        self.enrichments = FakeEnrichmentRepository()
        self.triage = FakeRepository()
        self.escalations = FakeEscalationRepository()
        self.audit = FakeAuditRepository()
        self.users = FakeUserRepository()
        self.outbox = FakeOutboxRepository()
        self.provisioning = FakeProvisioningRepository()


class FakeUnitOfWork:
    """In-memory Unit of Work that counts commits and rollbacks."""

    def __init__(self, repos: FakeRepos | None = None) -> None:
        self.repos = repos if repos is not None else FakeRepos()
        self.events = self.repos.events
        self.findings = self.repos.findings
        self.enrichments = self.repos.enrichments
        self.triage = self.repos.triage
        self.escalations = self.repos.escalations
        self.audit = self.repos.audit
        self.users = self.repos.users
        self.outbox = self.repos.outbox
        self.provisioning = self.repos.provisioning
        self.commit_count = 0
        self.rollback_count = 0
        self.enter_count = 0

    async def __aenter__(self) -> FakeUnitOfWork:
        self.enter_count += 1
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if exc_type is not None:
            await self.rollback()

    async def commit(self) -> None:
        self.commit_count += 1

    async def rollback(self) -> None:
        self.rollback_count += 1


class FakeUnitOfWorkFactory:
    """Hands out one FakeUnitOfWork per call and remembers every unit it created.

    Every unit sees the same repositories, so writes made through one unit are
    visible through the next - exactly as rows outlive Units of Work in a real
    database.
    """

    def __init__(self) -> None:
        self.units: list[FakeUnitOfWork] = []
        self.repos = FakeRepos()

    def __call__(self) -> FakeUnitOfWork:
        unit = FakeUnitOfWork(self.repos)
        self.units.append(unit)
        return unit

    @property
    def commit_count(self) -> int:
        return sum(unit.commit_count for unit in self.units)

    @property
    def rollback_count(self) -> int:
        return sum(unit.rollback_count for unit in self.units)


class FakeHealth:
    """HealthPort double. Every dependency starts healthy unless overridden."""

    def __init__(self, **statuses: HealthStatus) -> None:
        self._statuses: dict[str, HealthStatus] = {
            "db": "ok",
            "redis": "ok",
            "kafka": "ok",
            "llm": "disabled",
            "outbox": "disabled",
            "floci": "ok",
        }
        self._statuses.update(statuses)
        self.probed: list[str] = []

    async def _report(self, component: str) -> ComponentHealth:
        self.probed.append(component)
        status = self._statuses[component]
        return ComponentHealth(
            component=component,
            status=status,
            detail=None if status == "ok" else f"forced {status}",
            latency_ms=1.0,
        )

    async def db(self) -> ComponentHealth:
        return await self._report("db")

    async def redis(self) -> ComponentHealth:
        return await self._report("redis")

    async def kafka(self) -> ComponentHealth:
        return await self._report("kafka")

    async def llm(self) -> ComponentHealth:
        return await self._report("llm")

    async def outbox(self) -> ComponentHealth:
        return await self._report("outbox")

    async def floci(self) -> ComponentHealth:
        return await self._report("floci")
