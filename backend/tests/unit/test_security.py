"""Password hashing (Argon2id), the password policy and the JWT helpers."""

from __future__ import annotations

import pytest

from backend.core.security import (
    TokenExpiredError,
    TokenInvalidError,
    decode_token,
    hash_password,
    issue_token,
    verify_password,
)
from backend.domain.passwords import (
    PASSWORD_MIN_LENGTH,
    PasswordPolicyError,
    password_policy_problems,
    validate_password_policy,
)

VALID_PASSWORD = "Correct-Horse-9!"
SECRET = "a-secret-that-is-long-enough-0123456789"


def test_hash_uses_argon2id() -> None:
    assert hash_password(VALID_PASSWORD).startswith("$argon2id$")


def test_hashes_are_salted() -> None:
    assert hash_password(VALID_PASSWORD) != hash_password(VALID_PASSWORD)


def test_verify_accepts_the_right_password_only() -> None:
    token = hash_password(VALID_PASSWORD)

    assert verify_password(VALID_PASSWORD, token) is True
    assert verify_password("Wrong-Horse-9!", token) is False


def test_policy_accepts_a_password_with_every_character_class() -> None:
    assert password_policy_problems(VALID_PASSWORD) == []


@pytest.mark.parametrize(
    ("password", "missing"),
    [
        ("Aa1!short", "at least 12 characters"),
        ("lowercase-9-pass!", "an uppercase letter"),
        ("UPPERCASE-9-PASS!", "a lowercase letter"),
        ("No-Digits-Here!", "a digit"),
        ("NoSymbolsHere99", "a symbol"),
    ],
)
def test_policy_names_every_failed_rule(password: str, missing: str) -> None:
    assert missing in password_policy_problems(password)


def test_policy_reports_every_problem_at_once() -> None:
    problems = password_policy_problems("a")

    assert problems == [
        "at least 12 characters",
        "an uppercase letter",
        "a digit",
        "a symbol",
    ]


def test_validate_password_policy_raises_with_the_problems() -> None:
    with pytest.raises(PasswordPolicyError) as exc_info:
        validate_password_policy("a")

    assert len(exc_info.value.problems) == 4


def test_minimum_length_is_twelve() -> None:
    assert PASSWORD_MIN_LENGTH == 12


def test_issued_token_carries_its_claims() -> None:
    token = issue_token(subject="user-1", token_type="access", ttl_seconds=900, secret=SECRET)

    claims = decode_token(token, secret=SECRET)

    assert claims["sub"] == "user-1"
    assert claims["type"] == "access"
    assert claims["jti"]
    assert claims["exp"] > claims["iat"]


def test_a_caller_chosen_token_id_is_kept() -> None:
    token = issue_token(
        subject="user-1",
        token_type="refresh",
        ttl_seconds=60,
        secret=SECRET,
        jti="chosen-id",
    )

    assert decode_token(token, secret=SECRET)["jti"] == "chosen-id"


def test_extra_claims_cannot_override_the_core_claims() -> None:
    token = issue_token(
        subject="user-1",
        token_type="access",
        ttl_seconds=60,
        secret=SECRET,
        extra_claims={"sub": "attacker", "type": "refresh"},
    )

    claims = decode_token(token, secret=SECRET)

    assert claims["sub"] == "user-1"
    assert claims["type"] == "access"


def test_a_token_signed_with_another_secret_is_rejected() -> None:
    token = issue_token(subject="user-1", token_type="access", ttl_seconds=60, secret=SECRET)

    with pytest.raises(TokenInvalidError):
        decode_token(token, secret="a-different-secret-that-is-long-enough-0123")


def test_an_expired_token_is_rejected() -> None:
    token = issue_token(subject="user-1", token_type="access", ttl_seconds=-1, secret=SECRET)

    with pytest.raises(TokenExpiredError):
        decode_token(token, secret=SECRET)


def test_a_garbage_token_is_rejected() -> None:
    with pytest.raises(TokenInvalidError):
        decode_token("not.a.jwt", secret=SECRET)
