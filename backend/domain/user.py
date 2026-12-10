"""User aggregate and the roles the portal recognises.

Pure Python: no framework, no database, no HTTP. Email normalisation and
validation live here so every layer (use case, route, test) agrees on what an
address looks like.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from backend.domain.exceptions import ValidationError

Role = Literal["admin", "operator", "viewer"]

#: Every role the portal may grant, in increasing order of privilege.
ROLES: tuple[Role, ...] = ("admin", "operator", "viewer")

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_MAX_EMAIL_LENGTH = 320


def normalize_email(email: str) -> str:
    """Lowercase and trim an address, or raise :class:`ValidationError`."""
    normalized = email.strip().lower()
    if (
        not normalized
        or len(normalized) > _MAX_EMAIL_LENGTH
        or not _EMAIL_PATTERN.fullmatch(normalized)
    ):
        raise ValidationError("Enter a valid email address.")
    return normalized


@dataclass(frozen=True, slots=True)
class User:
    """An account of the provisioning portal.

    The current refresh token is part of the account rather than a separate
    table: exactly one is valid at a time, rotation replaces it and logout
    clears it.
    """

    id: UUID
    email: str
    password_hash: str
    role: Role
    is_active: bool
    created_at: datetime
    updated_at: datetime
    refresh_jti: UUID | None = None
    refresh_expires_at: datetime | None = None

    @classmethod
    def create(cls, *, email: str, password_hash: str, role: Role = "viewer") -> User:
        """Build a new, active account. The caller has already checked the password policy."""
        if role not in ROLES:
            raise ValidationError(f"{role!r} is not a role the portal recognises.")
        now = datetime.now(UTC)
        return cls(
            id=uuid4(),
            email=normalize_email(email),
            password_hash=password_hash,
            role=role,
            is_active=True,
            created_at=now,
            updated_at=now,
        )

    def disable(self) -> User:
        """Return the same account switched off (deactivation never deletes).

        Disabling also drops the refresh token, so a disabled account cannot
        keep a session alive.
        """
        return User(
            id=self.id,
            email=self.email,
            password_hash=self.password_hash,
            role=self.role,
            is_active=False,
            created_at=self.created_at,
            updated_at=datetime.now(UTC),
        )

    def activate(self) -> User:
        """Return the same account switched back on (refresh token stays revoked)."""
        return replace(self, is_active=True, updated_at=datetime.now(UTC))

    def with_role(self, role: Role) -> User:
        """Return the same account holding ``role``."""
        if role not in ROLES:
            raise ValidationError(f"{role!r} is not a role the portal recognises.")
        return replace(self, role=role, updated_at=datetime.now(UTC))

    def with_refresh_token(self, jti: UUID, expires_at: datetime) -> User:
        """Return the account holding ``jti`` as its only valid refresh token.

        Replacing the stored id is what makes rotation single-use: the previous
        token stops matching the moment this is persisted.
        """
        return User(
            id=self.id,
            email=self.email,
            password_hash=self.password_hash,
            role=self.role,
            is_active=self.is_active,
            created_at=self.created_at,
            updated_at=datetime.now(UTC),
            refresh_jti=jti,
            refresh_expires_at=expires_at,
        )

    def revoke_refresh_token(self) -> User:
        """Return the account with no usable refresh token (logout)."""
        return User(
            id=self.id,
            email=self.email,
            password_hash=self.password_hash,
            role=self.role,
            is_active=self.is_active,
            created_at=self.created_at,
            updated_at=datetime.now(UTC),
        )

    def is_refresh_token_current(self, jti: UUID, *, now: datetime | None = None) -> bool:
        """True when ``jti`` is this account's stored, unexpired refresh token."""
        if self.refresh_jti is None or self.refresh_jti != jti or self.refresh_expires_at is None:
            return False
        moment = now if now is not None else datetime.now(UTC)
        return self.refresh_expires_at > moment
