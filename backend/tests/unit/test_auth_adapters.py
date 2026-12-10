"""The security adapters: Argon2id hashing and JWTs behind their ports."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest

from backend.application.ports import PasswordHasherPort, TokenServicePort
from backend.domain.exceptions import TokenExpiredError, TokenInvalidError
from backend.domain.user import ROLES
from backend.infrastructure.security.auth_service import Argon2PasswordHasher, JwtTokenService

SECRET = "adapter-test-secret-that-is-long-enough-0123"
OTHER_SECRET = "a-completely-different-secret-long-enough-01"
PASSWORD = "Correct-Horse-9!"
ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(days=7)


def make_service() -> JwtTokenService:
    return JwtTokenService(secret=SECRET, access_ttl=ACCESS_TTL, refresh_ttl=REFRESH_TTL)


def test_the_adapters_satisfy_the_ports() -> None:
    """The annotations are the assertion: mypy checks them structurally."""
    hasher: PasswordHasherPort = Argon2PasswordHasher()
    tokens: TokenServicePort = make_service()

    assert callable(hasher.hash)
    assert callable(hasher.verify)
    assert callable(hasher.dummy_hash)
    assert callable(tokens.issue_access)
    assert callable(tokens.issue_refresh)
    assert callable(tokens.decode)


def test_hashing_round_trips_and_rejects_a_wrong_password() -> None:
    hasher = Argon2PasswordHasher()

    hashed = hasher.hash(PASSWORD)

    assert hashed != PASSWORD
    assert hasher.verify(PASSWORD, hashed) is True
    assert hasher.verify("Wrong-Horse-9!", hashed) is False


def test_the_dummy_hash_is_stable_and_verifies_to_false() -> None:
    hasher = Argon2PasswordHasher()

    assert hasher.dummy_hash() == hasher.dummy_hash()
    assert hasher.verify(PASSWORD, hasher.dummy_hash()) is False


def test_the_ttls_are_the_ones_given() -> None:
    service = make_service()

    assert service.access_ttl == ACCESS_TTL
    assert service.refresh_ttl == REFRESH_TTL


def test_an_access_token_decodes_to_the_account_and_role() -> None:
    service = make_service()
    user_id = uuid4()

    claims = service.decode(service.issue_access(user_id, "operator"))

    assert claims.user_id == user_id
    assert claims.kind == "access"
    assert claims.role == "operator"
    assert isinstance(claims.jti, UUID)  # a random id; only refresh jtis are stored
    assert claims.expires_at > datetime.now(UTC)


def test_a_refresh_token_carries_the_id_the_account_stores() -> None:
    service = make_service()
    user_id = uuid4()
    jti = uuid4()

    claims = service.decode(service.issue_refresh(user_id, jti))

    assert claims.kind == "refresh"
    assert claims.jti == jti
    assert claims.role is None


def test_a_token_signed_with_another_secret_is_refused() -> None:
    service = make_service()
    foreign = JwtTokenService(secret=OTHER_SECRET)

    with pytest.raises(TokenInvalidError):
        service.decode(foreign.issue_access(uuid4(), "admin"))


def test_an_expired_token_is_reported_as_expired() -> None:
    service = JwtTokenService(secret=SECRET, access_ttl=timedelta(seconds=-1))

    with pytest.raises(TokenExpiredError):
        service.decode(service.issue_access(uuid4(), "viewer"))


@pytest.mark.parametrize("garbage", ["", "not-a-token", "a.b.c", "{}"])
def test_a_token_that_is_not_a_token_is_refused(garbage: str) -> None:
    with pytest.raises(TokenInvalidError):
        make_service().decode(garbage)


def test_a_role_the_portal_does_not_know_is_dropped() -> None:
    """A role outside the domain's vocabulary is read as "no role"."""
    service = make_service()
    tampered = _re_sign(service.issue_access(uuid4(), "admin"), {"role": "superuser"})

    claims = service.decode(tampered)

    assert claims.role is None
    assert "superuser" not in ROLES


def _re_sign(token: str, claims: dict[str, object]) -> str:
    """Re-encode a token with different claims, signed with the same secret."""
    payload = jwt.decode(token, SECRET, algorithms=["HS256"])
    payload.update(claims)
    return jwt.encode(payload, SECRET, algorithm="HS256")
