"""The application end to end over ASGI: routing, error envelope, request ids, metrics.

Built by the real ``create_app`` with a test Container, so everything except
the infrastructure adapters is the production wiring.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import APIRouter, FastAPI

from backend.application.ports import ContainerPort
from backend.composition.app_factory import create_app
from backend.composition.container import Container
from backend.core.config import Settings
from backend.domain.exceptions import CostCapExceededError, ResourceNotFoundError
from backend.tests.containers import build_test_container
from backend.tests.fakes import FakeHealth


def _add_probe_routes(app: FastAPI) -> None:
    """Test-only routes that raise the kinds of exception the handlers map."""
    router = APIRouter()

    @router.get("/test/domain-error")
    async def domain_error() -> None:
        raise ResourceNotFoundError("Event 123 does not exist")

    @router.get("/test/cost-cap")
    async def cost_cap() -> None:
        raise CostCapExceededError(
            "Estimate exceeds the monthly cap",
            estimated_monthly_cost_dollars=812.5,
            monthly_cost_cap_dollars=500.0,
            resource_type="eks",
        )

    @router.get("/test/boom")
    async def boom() -> None:
        raise RuntimeError("internal detail: password=hunter2")

    @router.get("/test/query")
    async def query(q: int) -> dict[str, int]:
        return {"q": q}

    app.include_router(router)


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings, container=build_test_container(settings, health=FakeHealth()))
    _add_probe_routes(app)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http:
        yield http


def _make_app(settings: Settings, container: Container) -> httpx.AsyncClient:
    app = create_app(settings, container=container)
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    )


def test_container_satisfies_the_interface_facing_contract(settings: Settings) -> None:
    port: ContainerPort = build_test_container(settings, health=FakeHealth())

    assert callable(port.uow_factory)
    assert port.health is not None


async def test_healthz_is_live(client: httpx.AsyncClient) -> None:
    response = await client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_readyz_reports_a_flag_per_dependency(client: httpx.AsyncClient) -> None:
    response = await client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "components": {
            "db": True,
            "redis": True,
            "kafka": True,
            "llm": True,
            "outbox": True,
            "floci": True,
        },
    }


async def test_health_routes_are_also_available_under_the_api_prefix(
    client: httpx.AsyncClient,
) -> None:
    root = await client.get("/readyz")
    prefixed = await client.get("/api/v1/readyz")

    assert prefixed.status_code == 200
    assert prefixed.json() == root.json()
    assert (await client.get("/api/v1/health/db")).json() == (await client.get("/health/db")).json()


async def test_every_request_gets_a_request_id(client: httpx.AsyncClient) -> None:
    first, second = await client.get("/healthz"), await client.get("/healthz")

    assert first.headers["x-request-id"] != second.headers["x-request-id"]


async def test_a_valid_incoming_request_id_is_kept(client: httpx.AsyncClient) -> None:
    response = await client.get("/healthz", headers={"x-request-id": "trace-abc_123"})

    assert response.headers["x-request-id"] == "trace-abc_123"


async def test_an_untrusted_incoming_request_id_is_replaced(client: httpx.AsyncClient) -> None:
    response = await client.get("/healthz", headers={"x-request-id": "bad id with spaces"})

    assert response.headers["x-request-id"] != "bad id with spaces"
    assert response.headers["x-request-id"]


async def test_unknown_route_uses_the_error_envelope(client: httpx.AsyncClient) -> None:
    response = await client.get("/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == "not_found"
    assert body["error"]["request_id"] == response.headers["x-request-id"]


async def test_validation_errors_do_not_echo_the_input(client: httpx.AsyncClient) -> None:
    response = await client.get("/test/query", params={"q": "hunter2"})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert error["details"]["errors"] == [
        {
            "loc": ["query", "q"],
            "msg": "Input should be a valid integer, unable to parse string as an integer",
            "type": "int_parsing",
        }
    ]
    assert "hunter2" not in response.text


async def test_domain_errors_keep_their_details(client: httpx.AsyncClient) -> None:
    response = await client.get("/test/domain-error")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "resource_not_found"
    assert response.json()["error"]["message"] == "Event 123 does not exist"


async def test_cost_cap_errors_carry_the_estimate_and_the_cap(client: httpx.AsyncClient) -> None:
    response = await client.get("/test/cost-cap")

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "cost_cap_exceeded"
    assert error["details"] == {
        "estimated_monthly_cost_dollars": 812.5,
        "monthly_cost_cap_dollars": 500.0,
        "resource_type": "eks",
    }


async def test_unexpected_exceptions_never_leak_internals(client: httpx.AsyncClient) -> None:
    response = await client.get("/test/boom")

    assert response.status_code == 500
    assert response.json()["error"] == {
        "code": "internal_error",
        "message": "Internal server error.",
        "request_id": response.headers["x-request-id"],
    }
    assert "hunter2" not in response.text
    assert "Traceback" not in response.text


async def test_cors_allows_only_configured_origins(settings: Settings) -> None:
    container = build_test_container(settings, health=FakeHealth())
    async with _make_app(settings, container) as http:
        allowed = await http.options(
            "/healthz",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        refused = await http.options(
            "/healthz",
            headers={
                "Origin": "https://evil.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-origin" not in refused.headers


async def test_openapi_and_docs_are_served(client: httpx.AsyncClient) -> None:
    openapi = await client.get("/openapi.json")
    docs = await client.get("/docs")

    assert openapi.status_code == 200
    assert {"/healthz", "/readyz", "/health/{component}", "/api/v1/readyz"} <= set(
        openapi.json()["paths"]
    )
    assert docs.status_code == 200


async def test_metrics_endpoint_exposes_http_request_counters(client: httpx.AsyncClient) -> None:
    await client.get("/healthz")
    response = await client.get("/metrics")

    assert response.status_code == 200
    assert "http_requests_total" in response.text


async def test_unknown_component_is_rejected(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/not-a-component")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


async def test_real_probes_report_unreachable_dependencies(settings: Settings) -> None:
    """The real probes against dependencies that are down: db (SQLite) is fine, the rest are not."""
    container = build_test_container(settings)
    async with _make_app(settings, container) as http:
        ready = await http.get("/readyz")
        kafka = await http.get("/health/kafka")
        llm = await http.get("/health/llm")
        floci = await http.get("/health/floci")

    assert ready.status_code == 503
    assert ready.json() == {
        "status": "degraded",
        "components": {
            "db": True,
            "redis": False,
            "kafka": False,
            "llm": True,
            "outbox": True,
            "floci": False,
        },
    }
    assert kafka.status_code == 503
    assert kafka.json()["status"] == "degraded"
    assert kafka.json()["component"] == "kafka"
    assert llm.status_code == 200
    assert llm.json()["status"] == "ok"
    assert floci.status_code == 503


async def test_lifespan_builds_and_disposes_a_container(settings: Settings) -> None:
    app = create_app(settings)

    async with app.router.lifespan_context(app):
        assert isinstance(app.state.container, Container)
        assert app.state.container.settings is settings
    async with app.router.lifespan_context(app):
        pass  # a second startup/shutdown cycle must be clean as well
