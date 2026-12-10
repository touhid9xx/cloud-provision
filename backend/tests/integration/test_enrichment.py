"""Enrichment endpoints over ASGI: trigger, read-back, findings, permissions."""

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

RISKY_EVENT: dict[str, object] = {
    "source": "guardduty",
    "external_id": "evt-enrich-1",
    "event_type": "unauthorized_api_call",
    "severity": "high",
    "title": "Console login without MFA",
    "occurred_at": "2026-12-10T11:00:00Z",
    "payload": {"mfa_present": False, "failed_attempts": 7, "ip": "203.0.113.9", "user": "alice"},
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


async def ingest_risky(client: httpx.AsyncClient, headers: dict[str, str]) -> str:
    response = await client.post(f"{API}/events", json=RISKY_EVENT, headers=headers)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


async def test_manual_enrichment_creates_finding_and_moves_status(
    client: httpx.AsyncClient,
) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    event_id = await ingest_risky(client, admin)

    triggered = await client.post(f"{API}/events/{event_id}/enrich", headers=admin)
    again = await client.post(f"{API}/events/{event_id}/enrich", headers=admin)
    event = await client.get(f"{API}/events/{event_id}", headers=admin)

    assert triggered.status_code == 200
    body = triggered.json()
    assert body["created"] is True
    assert body["enrichment"]["risk_score"] >= 40
    assert "ip:203.0.113.9" in body["enrichment"]["indicators"]
    assert body["finding"] is not None
    assert body["finding"]["status"] == "open"
    assert again.json()["created"] is False
    assert again.json()["enrichment"]["id"] == body["enrichment"]["id"]
    assert event.json()["status"] == "enriched"


async def test_enrichment_read_back_and_404_before_enriching(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    event_id = await ingest_risky(client, admin)

    before = await client.get(f"{API}/events/{event_id}/enrichment", headers=admin)
    await client.post(f"{API}/events/{event_id}/enrich", headers=admin)
    after = await client.get(f"{API}/events/{event_id}/enrichment", headers=admin)
    missing = await client.get(f"{API}/events/{uuid4()}/enrichment", headers=admin)

    assert before.status_code == 404
    assert before.json()["error"]["code"] == "resource_not_found"
    assert after.status_code == 200
    assert after.json()["enrichment"]["event_id"] == event_id
    assert missing.status_code == 404


async def test_findings_endpoints(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    event_id = await ingest_risky(client, admin)
    triggered = await client.post(f"{API}/events/{event_id}/enrich", headers=admin)
    finding_id = triggered.json()["finding"]["id"]

    listed = await client.get(f"{API}/findings?status=open", headers=admin)
    one = await client.get(f"{API}/findings/{finding_id}", headers=admin)
    missing = await client.get(f"{API}/findings/{uuid4()}", headers=admin)

    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["findings"][0]["id"] == finding_id
    assert one.json()["event_id"] == event_id
    assert missing.status_code == 404


async def test_findings_search_with_q(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    event_id = await ingest_risky(client, admin)
    await client.post(f"{API}/events/{event_id}/enrich", headers=admin)

    by_title = await client.get(f"{API}/findings?status=open&q=Console", headers=admin)
    no_match = await client.get(f"{API}/findings?status=open&q=zzzznope", headers=admin)

    assert by_title.status_code == 200
    assert by_title.json()["total"] == 1
    assert by_title.json()["findings"][0]["event_id"] == event_id
    assert no_match.json()["total"] == 0


async def test_viewer_cannot_trigger_enrichment(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    viewer = await tokens_for(client, VIEWER_EMAIL)
    event_id = await ingest_risky(client, admin)

    response = await client.post(f"{API}/events/{event_id}/enrich", headers=viewer)
    read = await client.get(f"{API}/findings?status=open", headers=viewer)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    assert read.status_code == 200
