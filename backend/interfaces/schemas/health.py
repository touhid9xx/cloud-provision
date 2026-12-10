"""Response models for the health endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from backend.application.ports import HealthStatus


class HealthzResponse(BaseModel):
    """Liveness: the process can serve requests."""

    status: Literal["ok"] = "ok"


class ReadyzResponse(BaseModel):
    """Readiness: one flag per dependency, and the overall verdict.

    A flag is true when the dependency is healthy or deliberately not enabled.
    """

    status: Literal["ok", "degraded"]
    components: dict[str, bool] = Field(
        description="Dependency name to flag: true when healthy or not required."
    )


class ComponentHealthResponse(BaseModel):
    """Result of probing a single dependency."""

    component: str
    status: HealthStatus
    detail: str | None = None
    latency_ms: float
