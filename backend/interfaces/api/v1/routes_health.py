"""Health endpoints.

* ``GET /healthz``: liveness. Touches no dependency, so it never fails because
  a dependency is down.
* ``GET /readyz``: readiness. Probes every dependency concurrently, each under
  a hard timeout, and answers 503 when a required one is degraded.
* ``GET /health/{component}``: the probe result for one dependency.

The same router is mounted at the root (for probes and operators) and under
the API prefix (for API clients).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Literal

from fastapi import APIRouter, Depends, Response, status

from backend.application.ports import ComponentHealth, HealthPort
from backend.interfaces.deps import get_health
from backend.interfaces.schemas.health import (
    ComponentHealthResponse,
    HealthzResponse,
    ReadyzResponse,
)

router = APIRouter(tags=["health"])

HealthComponent = Literal["db", "redis", "kafka", "llm", "outbox", "floci"]

_PROBES: dict[HealthComponent, Callable[[HealthPort], Awaitable[ComponentHealth]]] = {
    "db": lambda health: health.db(),
    "redis": lambda health: health.redis(),
    "kafka": lambda health: health.kafka(),
    "llm": lambda health: health.llm(),
    "outbox": lambda health: health.outbox(),
    "floci": lambda health: health.floci(),
}

# Readiness only depends on what the core pipeline needs. The advisory LLM,
# the outbox relay and the AWS emulator are reported but never block readiness.
READY_REQUIRED: tuple[HealthComponent, ...] = ("db", "redis", "kafka")

_HEALTHY_STATUSES: frozenset[str] = frozenset({"ok", "disabled"})


async def collect_components(health: HealthPort) -> dict[HealthComponent, ComponentHealth]:
    """Run every probe concurrently. Each probe enforces its own timeout."""
    db, redis_, kafka, llm, outbox, floci = await asyncio.gather(
        _PROBES["db"](health),
        _PROBES["redis"](health),
        _PROBES["kafka"](health),
        _PROBES["llm"](health),
        _PROBES["outbox"](health),
        _PROBES["floci"](health),
    )
    return {
        "db": db,
        "redis": redis_,
        "kafka": kafka,
        "llm": llm,
        "outbox": outbox,
        "floci": floci,
    }


@router.get("/healthz", response_model=HealthzResponse, summary="Liveness probe")
async def healthz() -> HealthzResponse:
    return HealthzResponse()


@router.get("/readyz", response_model=ReadyzResponse, summary="Readiness probe")
async def readyz(response: Response, health: HealthPort = Depends(get_health)) -> ReadyzResponse:
    components = await collect_components(health)
    flags = {name: probe.status in _HEALTHY_STATUSES for name, probe in components.items()}
    if not all(flags[name] for name in READY_REQUIRED):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadyzResponse(status="degraded", components=flags)
    return ReadyzResponse(status="ok", components=flags)


@router.get(
    "/health/{component}",
    response_model=ComponentHealthResponse,
    summary="Probe one dependency",
    responses={503: {"model": ComponentHealthResponse, "description": "Dependency is degraded."}},
)
async def component_health(
    component: HealthComponent, response: Response, health: HealthPort = Depends(get_health)
) -> ComponentHealthResponse:
    probe = await _PROBES[component](health)
    if probe.status == "degraded":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ComponentHealthResponse(
        component=probe.component,
        status=probe.status,
        detail=probe.detail,
        latency_ms=probe.latency_ms,
    )
