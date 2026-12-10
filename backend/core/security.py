"""Password hashing and password policy (JWT helpers are completed in stage B2).

Passwords are hashed with Argon2id through passlib. The policy is a plain
function so the Pydantic request validators can reuse it.
"""

from __future__ import annotations

import re
from typing import Any, cast

from passlib.context import CryptContext

PASSWORD_MIN_LENGTH = 12

_PASSWORD_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("an uppercase letter", re.compile(r"[A-Z]")),
    ("a lowercase letter", re.compile(r"[a-z]")),
    ("a digit", re.compile(r"\d")),
    ("a symbol", re.compile(r"[^A-Za-z0-9\s]")),
)

# Argon2id is passlib's default variant for the "argon2" scheme.
_PASSWORD_CONTEXT = CryptContext(schemes=["argon2"], deprecated="auto")


class PasswordPolicyError(ValueError):
    """Raised when a candidate password fails the password policy."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("Password must contain " + ", ".join(problems) + ".")


def password_policy_problems(password: str) -> list[str]:
    """Return every policy rule the password fails. An empty list means it passes."""
    problems: list[str] = []
    if len(password) < PASSWORD_MIN_LENGTH:
        problems.append(f"at least {PASSWORD_MIN_LENGTH} characters")
    problems.extend(rule for rule, pattern in _PASSWORD_RULES if not pattern.search(password))
    return problems


def validate_password_policy(password: str) -> None:
    """Raise :class:`PasswordPolicyError` unless the password satisfies the policy."""
    problems = password_policy_problems(password)
    if problems:
        raise PasswordPolicyError(problems)


def hash_password(password: str) -> str:
    return cast(str, _PASSWORD_CONTEXT.hash(password))


def verify_password(password: str, password_hash: str) -> bool:
    return cast(bool, _PASSWORD_CONTEXT.verify(password, password_hash))


def issue_token(
    *,
    subject: str,
    token_type: str,
    ttl_seconds: int,
    secret: str,
    algorithm: str = "HS256",
) -> str:
    """Stub: JWT issuing is implemented in stage B2 together with the auth routes."""
    raise NotImplementedError("JWT issuing is implemented in stage B2")


def decode_token(token: str, *, secret: str, algorithm: str = "HS256") -> dict[str, Any]:
    """Stub: JWT verification is implemented in stage B2 together with the auth routes."""
    raise NotImplementedError("JWT verification is implemented in stage B2")
