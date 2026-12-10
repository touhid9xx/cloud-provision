"""Hardening middleware over ASGI: response headers + body size limit."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest

from backend.composition.app_factory import create_app
from backend.core.config import Settings
from backend.tests.containers import build_test_container
from backend.tests.fakes import FakeHealth

API = "/api/v1"


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings, container=build_test_container(settings, health=FakeHealth()))
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http:
        yield http


async def test_security_headers_on_success(client: httpx.AsyncClient) -> None:
    response = await client.get("/healthz")

    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "camera=()" in response.headers["permissions-policy"]
    assert "default-src 'none'" in response.headers["content-security-policy"]


async def test_security_headers_on_error_envelope(client: httpx.AsyncClient) -> None:
    response = await client.get("/does-not-exist")

    assert response.status_code == 404
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-request-id"] == response.json()["error"]["request_id"]


async def test_docs_are_exempt_from_the_csp(client: httpx.AsyncClient) -> None:
    response = await client.get("/docs")

    assert response.status_code == 200
    assert "content-security-policy" not in response.headers
    assert response.headers["x-content-type-options"] == "nosniff"


async def test_auth_responses_are_not_cacheable(client: httpx.AsyncClient) -> None:
    await client.post(
        f"{API}/auth/register",
        json={"email": "admin@example.com", "password": "Correct-Horse-9!"},
    )
    response = await client.post(
        f"{API}/auth/login",
        json={"email": "admin@example.com", "password": "Wrong-Password-1!"},
    )

    assert response.status_code == 401
    assert response.headers["cache-control"] == "no-store"


async def test_oversized_body_is_rejected_with_413(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/login",
        json={"email": f"{'a' * 6_000_000}@example.com", "password": "x"},
    )

    assert response.status_code == 413
    body = response.json()
    assert body["error"]["code"] == "payload_too_large"
    assert body["error"]["request_id"] == response.headers["x-request-id"]
    assert response.headers["x-frame-options"] == "DENY"
