"""Advisory endpoint over ASGI with the FakeLlmAdapter wired in."""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import uuid4

import httpx
import pytest

from backend.composition.app_factory import create_app
from backend.core.config import Settings
from backend.infrastructure.llm.adapters import FakeLlmAdapter
from backend.interfaces.rate_limit import limiter
from backend.tests.containers import build_test_container
from backend.tests.fakes import FakeHealth

API = "/api/v1"
PASSWORD = "Correct-Horse-9!"
ADMIN_EMAIL = "admin@example.com"

RISKY_EVENT: dict[str, object] = {
    "source": "guardduty",
    "external_id": "evt-adv-http-1",
    "event_type": "unauthorized_api_call",
    "severity": "high",
    "title": "Console login without MFA",
    "occurred_at": "2026-12-10T11:00:00Z",
    "payload": {"mfa_present": False, "failed_attempts": 7},
}


@pytest.fixture(autouse=True)
def reset_rate_limits() -> None:
    limiter.reset()


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(
        settings,
        container=build_test_container(settings, health=FakeHealth(), llm=FakeLlmAdapter()),
    )
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http:
        yield http


async def admin_tokens(client: httpx.AsyncClient) -> dict[str, str]:
    await client.post(f"{API}/auth/register", json={"email": ADMIN_EMAIL, "password": PASSWORD})
    response = await client.post(
        f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def ingest_risky(client: httpx.AsyncClient, headers: dict[str, str]) -> str:
    response = await client.post(f"{API}/events", json=RISKY_EVENT, headers=headers)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


async def test_advisory_round_trip(client: httpx.AsyncClient) -> None:
    admin = await admin_tokens(client)
    event_id = await ingest_risky(client, admin)
    await client.post(f"{API}/events/{event_id}/enrich", headers=admin)

    response = await client.post(f"{API}/events/{event_id}/advisory", headers=admin)

    assert response.status_code == 200
    body = response.json()
    assert body["event_id"] == event_id
    assert body["model"] == "fake-advisory-v1"
    assert "Fake advisory" in body["suggestion"]


async def test_unenriched_event_has_no_advisory(client: httpx.AsyncClient) -> None:
    admin = await admin_tokens(client)
    event_id = await ingest_risky(client, admin)

    response = await client.post(f"{API}/events/{event_id}/advisory", headers=admin)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "resource_not_found"


async def test_missing_event_is_not_found(client: httpx.AsyncClient) -> None:
    admin = await admin_tokens(client)

    response = await client.post(f"{API}/events/{uuid4()}/advisory", headers=admin)

    assert response.status_code == 404


async def test_advisory_requires_authentication(client: httpx.AsyncClient) -> None:
    response = await client.post(f"{API}/events/{uuid4()}/advisory")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"
