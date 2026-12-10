"""Health route handlers, driven directly with a fake HealthPort (no HTTP, no I/O)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import Response

from backend.interfaces.api.v1.routes_health import READY_REQUIRED, component_health, readyz
from backend.interfaces.schemas.health import ComponentHealthResponse
from backend.tests.fakes import FakeHealth

ALL_HEALTHY_FLAGS = {
    "db": True,
    "redis": True,
    "kafka": True,
    "llm": True,
    "outbox": True,
    "floci": True,
}


async def test_readyz_is_ok_when_required_dependencies_pass() -> None:
    response = Response()

    body = await readyz(response, FakeHealth())

    assert response.status_code == 200
    assert body.status == "ok"
    assert body.components == ALL_HEALTHY_FLAGS


@pytest.mark.parametrize("component", READY_REQUIRED)
async def test_any_failed_required_dependency_makes_readiness_fail(component: str) -> None:
    response = Response()
    overrides: dict[str, Any] = {component: "degraded"}

    body = await readyz(response, FakeHealth(**overrides))

    assert response.status_code == 503
    assert body.status == "degraded"
    assert body.components[component] is False
    assert sum(body.components.values()) == len(ALL_HEALTHY_FLAGS) - 1


async def test_optional_dependencies_are_reported_but_never_block_readiness() -> None:
    response = Response()

    body = await readyz(response, FakeHealth(llm="degraded", outbox="degraded", floci="degraded"))

    assert response.status_code == 200
    assert body.status == "ok"
    assert body.components["llm"] is False
    assert body.components["outbox"] is False
    assert body.components["floci"] is False


async def test_readyz_probes_every_dependency() -> None:
    health = FakeHealth()

    await readyz(Response(), health)

    assert sorted(health.probed) == ["db", "floci", "kafka", "llm", "outbox", "redis"]


async def test_component_health_reports_a_healthy_dependency() -> None:
    response = Response()

    body = await component_health("kafka", response, FakeHealth())

    assert response.status_code == 200
    assert body == ComponentHealthResponse(
        component="kafka", status="ok", detail=None, latency_ms=1.0
    )


async def test_component_health_returns_503_when_degraded() -> None:
    response = Response()

    body = await component_health("db", response, FakeHealth(db="degraded"))

    assert response.status_code == 503
    assert body.status == "degraded"
    assert body.detail == "forced degraded"


async def test_component_health_probes_only_the_requested_dependency() -> None:
    health = FakeHealth()

    await component_health("outbox", Response(), health)

    assert health.probed == ["outbox"]
