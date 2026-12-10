"""The password policy: plain functions, no hashing, no I/O.

Lives in the domain because it is a business rule ("what is an acceptable
password"), so the use case can enforce it no matter which entrypoint asks.
"""

from __future__ import annotations

import re

from backend.domain.exceptions import ValidationError

PASSWORD_MIN_LENGTH = 12

#: Each rule reports the human phrase it expects.
_PASSWORD_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("an uppercase letter", re.compile(r"[A-Z]")),
    ("a lowercase letter", re.compile(r"[a-z]")),
    ("a digit", re.compile(r"\d")),
    ("a symbol", re.compile(r"[^A-Za-z0-9\s]")),
)


class PasswordPolicyError(ValidationError):
    """A candidate password fails the policy. ``problems`` lists every failed rule."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__(
            "Password must contain " + ", ".join(problems) + ".",
            details={"problems": problems},
        )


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
