"""Authentication over ASGI: the real app, real Argon2, real JWTs, SQLite.

The first account of a fresh app becomes the admin, so these tests always
register in order: admin first, viewer second. Every test gets a fresh app
(fresh database), and the module-level rate limiter is reset before each
test so a limit consumed in one case never bleeds into the next.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest

from backend.composition.app_factory import create_app
from backend.core.config import Settings
from backend.interfaces.rate_limit import limiter
from backend.tests.containers import build_test_container
from backend.tests.fakes import FakeHealth

API = "/api/v1/auth"
PASSWORD = "Correct-Horse-9!"
ADMIN_EMAIL = "admin@example.com"
VIEWER_EMAIL = "viewer@example.com"


@pytest.fixture(autouse=True)
def reset_rate_limits() -> None:
    """The limiter lives for the whole process; forget every consumed window."""
    limiter.reset()


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings, container=build_test_container(settings, health=FakeHealth()))
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http:
        yield http


async def register(
    client: httpx.AsyncClient, email: str, password: str = PASSWORD
) -> httpx.Response:
    return await client.post(f"{API}/register", json={"email": email, "password": password})


async def login(
    client: httpx.AsyncClient, email: str, password: str = PASSWORD
) -> dict[str, object]:
    response = await client.post(f"{API}/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    body = response.json()
    assert isinstance(body, dict)
    return body


def bearer(tokens: dict[str, object]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


# --------------------------------------------------------------------------------------
# Register
# --------------------------------------------------------------------------------------
async def test_the_first_account_is_the_admin_and_leaks_nothing(client: httpx.AsyncClient) -> None:
    response = await register(client, "  Admin@Example.com  ")

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "email", "role", "is_active", "created_at"}
    assert body["role"] == "admin"
    assert body["email"] == "admin@example.com"  # normalized on the way in
    assert body["is_active"] is True
    assert "password" not in response.text


async def test_the_second_account_is_a_viewer(client: httpx.AsyncClient) -> None:
    await register(client, ADMIN_EMAIL)
    response = await register(client, VIEWER_EMAIL)

    assert response.status_code == 201
    assert response.json()["role"] == "viewer"


async def test_a_duplicate_address_is_a_conflict(client: httpx.AsyncClient) -> None:
    await register(client, ADMIN_EMAIL)
    response = await register(client, "ADMIN@example.com")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


async def test_a_weak_password_is_refused_by_the_policy(client: httpx.AsyncClient) -> None:
    response = await register(client, ADMIN_EMAIL, password="too-short")

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert "at least 12 characters" in error["details"]["problems"]


async def test_a_malformed_address_is_refused(client: httpx.AsyncClient) -> None:
    response = await register(client, "not-an-email")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# --------------------------------------------------------------------------------------
# Login
# --------------------------------------------------------------------------------------
async def test_login_answers_with_a_bearer_pair(client: httpx.AsyncClient) -> None:
    await register(client, ADMIN_EMAIL)

    tokens = await login(client, ADMIN_EMAIL)

    assert tokens["token_type"] == "bearer"
    assert tokens["expires_in"] == 900
    assert tokens["access_token"] != tokens["refresh_token"]


async def test_a_wrong_password_and_an_unknown_address_answer_the_same(
    client: httpx.AsyncClient,
) -> None:
    await register(client, ADMIN_EMAIL)

    wrong = await client.post(
        f"{API}/login", json={"email": ADMIN_EMAIL, "password": "Nope-12345!"}
    )
    unknown = await client.post(
        f"{API}/login", json={"email": "ghost@example.com", "password": PASSWORD}
    )

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["code"] == unknown.json()["error"]["code"] == "invalid_credentials"
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


# --------------------------------------------------------------------------------------
# Who am I
# --------------------------------------------------------------------------------------
async def test_me_returns_the_account_behind_the_token(client: httpx.AsyncClient) -> None:
    await register(client, ADMIN_EMAIL)
    tokens = await login(client, ADMIN_EMAIL)

    response = await client.get(f"{API}/me", headers=bearer(tokens))

    assert response.status_code == 200
    assert response.json()["email"] == ADMIN_EMAIL
    assert response.json()["role"] == "admin"


async def test_me_without_a_token_is_refused(client: httpx.AsyncClient) -> None:
    response = await client.get(f"{API}/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


async def test_me_with_a_garbage_token_is_refused(client: httpx.AsyncClient) -> None:
    response = await client.get(f"{API}/me", headers={"Authorization": "Bearer not.a.token"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


async def test_me_with_a_refresh_token_is_refused(client: httpx.AsyncClient) -> None:
    await register(client, ADMIN_EMAIL)
    tokens = await login(client, ADMIN_EMAIL)

    response = await client.get(
        f"{API}/me",
        headers={"Authorization": f"Bearer {tokens['refresh_token']}"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


# --------------------------------------------------------------------------------------
# Refresh and logout
# --------------------------------------------------------------------------------------
async def test_refresh_rotates_the_pair_and_rejects_the_old_token(
    client: httpx.AsyncClient,
) -> None:
    await register(client, ADMIN_EMAIL)
    first = await login(client, ADMIN_EMAIL)

    second = await client.post(f"{API}/refresh", json={"refresh_token": first["refresh_token"]})
    replay = await client.post(f"{API}/refresh", json={"refresh_token": first["refresh_token"]})

    assert second.status_code == 200
    assert second.json()["access_token"] != first["access_token"]
    assert second.json()["refresh_token"] != first["refresh_token"]
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "token_revoked"


async def test_refresh_refuses_an_access_token(client: httpx.AsyncClient) -> None:
    await register(client, ADMIN_EMAIL)
    tokens = await login(client, ADMIN_EMAIL)

    response = await client.post(f"{API}/refresh", json={"refresh_token": tokens["access_token"]})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


async def test_logout_revokes_the_refresh_token(client: httpx.AsyncClient) -> None:
    await register(client, ADMIN_EMAIL)
    tokens = await login(client, ADMIN_EMAIL)

    out = await client.post(
        f"{API}/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers=bearer(tokens),
    )
    replay = await client.post(f"{API}/refresh", json={"refresh_token": tokens["refresh_token"]})

    assert out.status_code == 204
    assert out.content == b""
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "token_revoked"


async def test_logout_needs_a_token_of_its_own(client: httpx.AsyncClient) -> None:
    response = await client.post(f"{API}/logout", json={})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


# --------------------------------------------------------------------------------------
# Roles
# --------------------------------------------------------------------------------------
async def test_a_viewer_may_not_list_accounts_but_the_admin_may(
    client: httpx.AsyncClient,
) -> None:
    await register(client, ADMIN_EMAIL)
    await register(client, VIEWER_EMAIL)
    viewer = await login(client, VIEWER_EMAIL)
    admin = await login(client, ADMIN_EMAIL)

    refused = await client.get(f"{API}/users", headers=bearer(viewer))
    allowed = await client.get(f"{API}/users", headers=bearer(admin))

    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "forbidden"
    assert allowed.status_code == 200
    assert [account["email"] for account in allowed.json()["users"]] == [
        ADMIN_EMAIL,
        VIEWER_EMAIL,
    ]


# --------------------------------------------------------------------------------------
# Rate limiting
# --------------------------------------------------------------------------------------
async def test_login_stops_after_five_attempts_per_minute(client: httpx.AsyncClient) -> None:
    await register(client, ADMIN_EMAIL)

    attempts = [
        await client.post(f"{API}/login", json={"email": ADMIN_EMAIL, "password": f"Wrong-{i}!"})
        for i in range(5)
    ]
    blocked = await client.post(f"{API}/login", json={"email": ADMIN_EMAIL, "password": PASSWORD})
    # The limit belongs to /login only: other endpoints still answer.
    still_registering = await client.post(
        f"{API}/register", json={"email": VIEWER_EMAIL, "password": PASSWORD}
    )

    assert [response.status_code for response in attempts] == [401] * 5
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
    assert still_registering.status_code == 201


# --------------------------------------------------------------------------------------
# Account administration (F9)
# --------------------------------------------------------------------------------------
async def tokens_for(client: httpx.AsyncClient, email: str) -> dict[str, str]:
    await register(client, email)
    return bearer(await login(client, email))


async def _account_id(client: httpx.AsyncClient, headers: dict[str, str], email: str) -> str:
    users = await client.get(f"{API}/users", headers=headers)
    assert users.status_code == 200, users.text
    return str(next(a["id"] for a in users.json()["users"] if a["email"] == email))


async def test_admin_can_change_roles_and_toggle_activation(
    client: httpx.AsyncClient,
) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    await tokens_for(client, VIEWER_EMAIL)
    viewer_id = await _account_id(client, admin, VIEWER_EMAIL)

    roled = await client.post(
        f"{API}/users/{viewer_id}/role", json={"role": "operator"}, headers=admin
    )
    disabled = await client.post(f"{API}/users/{viewer_id}/disable", headers=admin)
    login_disabled = await client.post(
        f"{API}/login", json={"email": VIEWER_EMAIL, "password": PASSWORD}
    )
    activated = await client.post(f"{API}/users/{viewer_id}/activate", headers=admin)
    login_back = await client.post(
        f"{API}/login", json={"email": VIEWER_EMAIL, "password": PASSWORD}
    )

    assert roled.status_code == 200
    assert roled.json()["role"] == "operator"
    assert disabled.json()["is_active"] is False
    assert login_disabled.status_code == 403
    assert login_disabled.json()["error"]["code"] == "inactive_user"
    assert activated.json()["is_active"] is True
    assert login_back.status_code == 200


async def test_admin_cannot_demote_or_disable_themselves(client: httpx.AsyncClient) -> None:
    admin = await tokens_for(client, ADMIN_EMAIL)
    admin_id = await _account_id(client, admin, ADMIN_EMAIL)

    role = await client.post(f"{API}/users/{admin_id}/role", json={"role": "viewer"}, headers=admin)
    disabled = await client.post(f"{API}/users/{admin_id}/disable", headers=admin)

    assert role.status_code == 422
    assert role.json()["error"]["code"] == "validation_error"
    assert disabled.status_code == 422


async def test_viewer_cannot_administer_accounts(client: httpx.AsyncClient) -> None:
    await tokens_for(client, ADMIN_EMAIL)
    viewer = await tokens_for(client, VIEWER_EMAIL)
    viewer_id = await _account_id(client, await tokens_for(client, ADMIN_EMAIL), VIEWER_EMAIL)

    response = await client.post(
        f"{API}/users/{viewer_id}/role", json={"role": "admin"}, headers=viewer
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
