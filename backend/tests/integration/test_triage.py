"""Triage + audit endpoints over ASGI: transitions, permissions, trail."""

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
    "external_id": "evt-triage-http-1",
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
    app = create_app(settings, container=build_test_container(settings, health=FakeHealth()))
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http:
        yield http


async def tokens_for(client: httpx.AsyncClient, email: str) -> dict[str, str]:
    await client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD})
    response = await client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def enriched_finding(client: httpx.AsyncClient, admin: dict[str, str]) -> tuple[str, str]:
    created = await client.post(f"{API}/events", json=RISKY_EVENT, headers=admin)
    assert created.status_code == 201, created.text
    event_id = str(created.json()["id"])
    enriched = await client.post(f"{API}/events/{event_id}/enrich", headers=admin)
    assert enriched.status_code == 200, enriched.text
    return event_id, str(enriched.json()["finding"]["id"])


async def test_triage_happy_path_audits_and_triages(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    event_id, finding_id = await enriched_finding(client, admin)

    acked = await client.post(
        f"{API}/findings/{finding_id}/triage", json={"status": "acknowledged"}, headers=admin
    )
    again = await client.post(
        f"{API}/findings/{finding_id}/triage", json={"status": "acknowledged"}, headers=admin
    )
    event = await client.get(f"{API}/events/{event_id}", headers=admin)
    audit = await client.get(f"{API}/audit", headers=admin)

    assert acked.status_code == 200
    assert acked.json()["status"] == "acknowledged"
    assert again.status_code == 200
    assert event.json()["status"] == "triaged"
    assert audit.status_code == 200
    assert audit.json()["total"] == 1  # the idempotent re-ack wrote nothing
    assert audit.json()["entries"][0]["action"] == "finding.acknowledged"
    assert audit.json()["entries"][0]["subject_id"] == finding_id


async def test_illegal_transition_is_a_validation_error(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    _, finding_id = await enriched_finding(client, admin)
    await client.post(
        f"{API}/findings/{finding_id}/triage", json={"status": "closed"}, headers=admin
    )

    reopened = await client.post(
        f"{API}/findings/{finding_id}/triage", json={"status": "open"}, headers=admin
    )

    assert reopened.status_code == 422
    assert reopened.json()["error"]["code"] == "validation_error"


async def test_viewer_cannot_triage_or_read_audit(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    viewer = await tokens_for(client, VIEWER_EMAIL)
    _, finding_id = await enriched_finding(client, admin)

    triage = await client.post(
        f"{API}/findings/{finding_id}/triage", json={"status": "closed"}, headers=viewer
    )
    audit = await client.get(f"{API}/audit", headers=viewer)

    assert triage.status_code == 403
    assert triage.json()["error"]["code"] == "forbidden"
    assert audit.status_code == 403


async def test_triaging_a_missing_finding_is_not_found(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)

    response = await client.post(
        f"{API}/findings/{uuid4()}/triage", json={"status": "closed"}, headers=admin
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "resource_not_found"
