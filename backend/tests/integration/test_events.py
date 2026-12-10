"""Events over ASGI: ingest permissions, idempotency, reads, error envelope.

The first account is the admin (who may ingest); the second is a viewer (who
may read but not ingest). Every test gets a fresh app and database.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import uuid4

import httpx
import pytest

from backend.composition.app_factory import create_app
from backend.core.config import Settings
from backend.interfaces.rate_limit import limiter
from backend.tests.containers import build_test_container
from backend.tests.fakes import FakeHealth

API = "/api/v1"
PASSWORD = "Correct-Horse-9!"
ADMIN_EMAIL = "admin@example.com"
VIEWER_EMAIL = "viewer@example.com"

EVENT_PAYLOAD: dict[str, object] = {
    "source": "guardduty",
    "external_id": "evt-http-1",
    "event_type": "unauthorized_api_call",
    "severity": "high",
    "title": "Console login without MFA",
    "summary": "MFA was not presented for the console sign-in.",
    "occurred_at": "2026-12-10T11:00:00Z",
    "payload": {"user": "alice", "ip": "203.0.113.7"},
}


@pytest.fixture(autouse=True)
def reset_rate_limits() -> None:
    limiter.reset()


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings, container=build_test_container(settings, health=FakeHealth()))
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http:
        yield http


async def tokens_for(client: httpx.AsyncClient, email: str) -> dict[str, str]:
    await client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD})
    response = await client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def test_an_admin_ingests_an_event(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)

    response = await client.post(f"{API}/events", json=EVENT_PAYLOAD, headers=admin)

    assert response.status_code == 201
    body = response.json()
    assert body["source"] == "guardduty"
    assert body["severity"] == "high"
    assert body["status"] == "received"
    assert body["payload"] == {"user": "alice", "ip": "203.0.113.7"}


async def test_resubmitting_the_same_event_is_idempotent(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    first = await client.post(f"{API}/events", json=EVENT_PAYLOAD, headers=admin)
    second = await client.post(
        f"{API}/events",
        json={**EVENT_PAYLOAD, "title": "Changed title, same key"},
        headers=admin,
    )

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["title"] == "Console login without MFA"


async def test_a_viewer_may_not_ingest_but_may_read(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    viewer = await tokens_for(client, VIEWER_EMAIL)
    await client.post(f"{API}/events", json=EVENT_PAYLOAD, headers=admin)

    refused = await client.post(f"{API}/events", json=EVENT_PAYLOAD, headers=viewer)
    listed = await client.get(f"{API}/events", headers=viewer)

    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "forbidden"
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["events"][0]["external_id"] == "evt-http-1"


async def test_ingest_requires_authentication(client: httpx.AsyncClient) -> None:
    response = await client.post(f"{API}/events", json=EVENT_PAYLOAD)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


async def test_get_one_event_and_a_missing_one(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    created = await client.post(f"{API}/events", json=EVENT_PAYLOAD, headers=admin)

    found = await client.get(f"{API}/events/{created.json()['id']}", headers=admin)
    missing = await client.get(f"{API}/events/{uuid4()}", headers=admin)

    assert found.status_code == 200
    assert found.json()["external_id"] == "evt-http-1"
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "resource_not_found"


async def test_an_unknown_severity_is_a_validation_error(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)

    response = await client.post(
        f"{API}/events", json={**EVENT_PAYLOAD, "severity": "catastrophic"}, headers=admin
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


async def test_list_filters_by_severity_and_source(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    await client.post(f"{API}/events", json=EVENT_PAYLOAD, headers=admin)
    await client.post(
        f"{API}/events",
        json={**EVENT_PAYLOAD, "external_id": "evt-low-1", "severity": "low", "source": "other"},
        headers=admin,
    )

    high = await client.get(f"{API}/events?severity=high", headers=admin)
    low_other = await client.get(f"{API}/events?severity=low&source=other", headers=admin)
    bogus = await client.get(f"{API}/events?severity=catastrophic", headers=admin)

    assert high.status_code == 200
    assert high.json()["total"] == 1
    assert low_other.json()["total"] == 1
    assert low_other.json()["events"][0]["external_id"] == "evt-low-1"
    assert bogus.status_code == 422
    assert bogus.json()["error"]["code"] == "invalid_request"


async def test_list_searches_with_q(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    await client.post(f"{API}/events", json=EVENT_PAYLOAD, headers=admin)
    await client.post(
        f"{API}/events",
        json={
            **EVENT_PAYLOAD,
            "external_id": "evt-plain-1",
            "title": "Routine probe",
            "summary": "Nothing relevant here.",
        },
        headers=admin,
    )

    found = await client.get(f"{API}/events?q=console", headers=admin)
    all_events = await client.get(f"{API}/events?q=%20%20", headers=admin)

    assert found.status_code == 200
    assert found.json()["total"] == 1
    assert found.json()["events"][0]["external_id"] == "evt-http-1"
    assert all_events.json()["total"] == 2


async def test_a_naive_timestamp_is_refused_by_the_domain(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)

    response = await client.post(
        f"{API}/events", json={**EVENT_PAYLOAD, "occurred_at": "2026-12-10T11:00:00"}, headers=admin
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
