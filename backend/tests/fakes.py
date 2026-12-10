"""In-memory test doubles. No network, no database, no sleeps."""

from __future__ import annotations

from collections.abc import Callable
from types import TracebackType
from typing import Any

from backend.application.ports import ComponentHealth, HealthStatus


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


class FakeUnitOfWork:
    """In-memory Unit of Work that counts commits and rollbacks."""

    def __init__(self) -> None:
        self.events = FakeRepository()
        self.findings = FakeRepository()
        self.enrichments = FakeRepository()
        self.triage = FakeRepository()
        self.escalations = FakeRepository()
        self.audit = FakeRepository()
        self.users = FakeRepository()
        self.outbox = FakeRepository()
        self.provisioning = FakeRepository()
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
    """Hands out one FakeUnitOfWork per call and remembers every unit it created."""

    def __init__(self) -> None:
        self.units: list[FakeUnitOfWork] = []

    def __call__(self) -> FakeUnitOfWork:
        unit = FakeUnitOfWork()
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
