"""Password hashing (Argon2id), password policy and the JWT stubs."""

from __future__ import annotations

import pytest

from backend.core.security import (
    PASSWORD_MIN_LENGTH,
    PasswordPolicyError,
    decode_token,
    hash_password,
    issue_token,
    password_policy_problems,
    validate_password_policy,
    verify_password,
)

VALID_PASSWORD = "Correct-Horse-9!"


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


def test_jwt_helpers_are_stubs_until_stage_b2() -> None:
    with pytest.raises(NotImplementedError, match="stage B2"):
        issue_token(subject="user-1", token_type="access", ttl_seconds=900, secret="s" * 32)
    with pytest.raises(NotImplementedError, match="stage B2"):
        decode_token("header.payload.signature", secret="s" * 32)
