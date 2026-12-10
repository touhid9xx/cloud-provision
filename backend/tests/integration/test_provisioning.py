"""Provisioning intake + escalations over ASGI: policy, approvals, permissions."""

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

REQUEST_BODY: dict[str, object] = {
    "resource_type": "vpc",
    "region": "us-east-1",
    "name": "team-sandbox-vpc",
    "config": {"cidr": "10.0.0.0/16"},
    "estimated_monthly_cost_dollars": 120.50,
}

RISKY_EVENT: dict[str, object] = {
    "source": "guardduty",
    "external_id": "evt-b7-http-1",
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


async def test_any_signed_in_account_can_submit_a_request(client: httpx.AsyncClient) -> None:
    await tokens_for(client, ADMIN_EMAIL)
    viewer = await tokens_for(client, VIEWER_EMAIL)

    response = await client.post(f"{API}/provisioning/requests", json=REQUEST_BODY, headers=viewer)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "pending_approval"
    assert body["estimated_monthly_cost_cents"] == 12050
    assert body["estimated_monthly_cost_dollars"] == 120.5


async def test_unapproved_type_and_over_cap_are_refused(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)

    bad_type = await client.post(
        f"{API}/provisioning/requests",
        json={**REQUEST_BODY, "resource_type": "lambda"},
        headers=admin,
    )
    over_cap = await client.post(
        f"{API}/provisioning/requests",
        json={**REQUEST_BODY, "estimated_monthly_cost_dollars": 99999.0},
        headers=admin,
    )
    bad_region = await client.post(
        f"{API}/provisioning/requests",
        json={**REQUEST_BODY, "region": "nowhere"},
        headers=admin,
    )

    assert bad_type.status_code == 422
    assert bad_type.json()["error"]["code"] == "unsupported_resource_type"
    assert over_cap.status_code == 422
    assert over_cap.json()["error"]["code"] == "cost_cap_exceeded"
    assert over_cap.json()["error"]["details"]["monthly_cost_cap_dollars"] == 500.0
    assert bad_region.status_code == 422
    assert bad_region.json()["error"]["code"] == "validation_error"


async def test_approval_flow_and_permissions(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    viewer = await tokens_for(client, VIEWER_EMAIL)
    created = await client.post(f"{API}/provisioning/requests", json=REQUEST_BODY, headers=viewer)
    request_id = str(created.json()["id"])

    viewer_decide = await client.post(
        f"{API}/provisioning/requests/{request_id}/decide",
        json={"decision": "approved"},
        headers=viewer,
    )
    approved = await client.post(
        f"{API}/provisioning/requests/{request_id}/decide",
        json={"decision": "approved"},
        headers=admin,
    )
    again = await client.post(
        f"{API}/provisioning/requests/{request_id}/decide",
        json={"decision": "approved"},
        headers=admin,
    )
    opposite = await client.post(
        f"{API}/provisioning/requests/{request_id}/decide",
        json={"decision": "rejected"},
        headers=admin,
    )
    audit = await client.get(f"{API}/audit", headers=admin)

    assert viewer_decide.status_code == 403
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["decided_by"] is not None
    assert again.status_code == 200
    assert opposite.status_code == 422
    actions = [entry["action"] for entry in audit.json()["entries"]]
    assert actions.count("provisioning.approved") == 1
    assert "provisioning.requested" in actions


async def test_escalation_flow(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    viewer = await tokens_for(client, VIEWER_EMAIL)
    created = await client.post(f"{API}/events", json=RISKY_EVENT, headers=admin)
    event_id = str(created.json()["id"])
    enriched = await client.post(f"{API}/events/{event_id}/enrich", headers=admin)
    finding_id = str(enriched.json()["finding"]["id"])

    viewer_escalate = await client.post(
        f"{API}/findings/{finding_id}/escalate", json={"reason": "please"}, headers=viewer
    )
    escalated = await client.post(
        f"{API}/findings/{finding_id}/escalate",
        json={"reason": "Needs IR lead review"},
        headers=admin,
    )
    escalation_id = str(escalated.json()["id"])
    listed = await client.get(f"{API}/escalations?status=open", headers=admin)
    closed = await client.post(
        f"{API}/escalations/{escalation_id}/status", json={"status": "closed"}, headers=admin
    )
    reopened = await client.post(
        f"{API}/escalations/{escalation_id}/status", json={"status": "open"}, headers=admin
    )

    assert viewer_escalate.status_code == 403
    assert escalated.status_code == 201
    assert escalated.json()["severity"] == "critical"
    assert listed.json()["total"] == 1
    assert closed.json()["status"] == "closed"
    assert closed.json()["resolved_at"] is not None
    assert reopened.status_code == 422


async def test_request_search_and_finding_scoped_escalations(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    created = await client.post(f"{API}/provisioning/requests", json=REQUEST_BODY, headers=admin)
    assert created.status_code == 201, created.text

    by_name = await client.get(f"{API}/provisioning/requests?q=sandbox", headers=admin)
    no_match = await client.get(f"{API}/provisioning/requests?q=zzzznope", headers=admin)

    assert by_name.json()["total"] == 1
    assert by_name.json()["requests"][0]["name"] == "team-sandbox-vpc"
    assert no_match.json()["total"] == 0

    event = await client.post(f"{API}/events", json=RISKY_EVENT, headers=admin)
    event_id = str(event.json()["id"])
    enriched = await client.post(f"{API}/events/{event_id}/enrich", headers=admin)
    finding_id = str(enriched.json()["finding"]["id"])
    await client.post(
        f"{API}/findings/{finding_id}/escalate", json={"reason": "needs eyes"}, headers=admin
    )

    scoped = await client.get(f"{API}/escalations?finding_id={finding_id}", headers=admin)
    unscoped = await client.get(f"{API}/escalations?finding_id={uuid4()}", headers=admin)

    assert scoped.json()["total"] == 1
    assert scoped.json()["escalations"][0]["finding_id"] == finding_id
    assert unscoped.json()["total"] == 0


async def test_missing_objects_are_not_found(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)

    request_response = await client.get(f"{API}/provisioning/requests/{uuid4()}", headers=admin)
    escalation_response = await client.get(f"{API}/escalations/{uuid4()}", headers=admin)

    assert request_response.status_code == 404
    assert request_response.json()["error"]["code"] == "resource_not_found"
    assert escalation_response.status_code == 404
