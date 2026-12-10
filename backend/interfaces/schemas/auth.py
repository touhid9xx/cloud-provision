"""Request and response shapes for the authentication endpoints.

The email is a plain string rather than a pydantic email type on purpose: what
counts as a valid address is a domain rule (:func:`backend.domain.user.
normalize_email`), so a malformed address answers with the domain's
``validation_error`` instead of a framework's.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from backend.application.use_cases.auth import TokenPair
from backend.domain.user import Role, User


class RegisterRequest(BaseModel):
    """A new account. Any account created here is a viewer unless it is the first."""

    email: str = Field(min_length=3, max_length=320, examples=["operator@example.com"])
    password: str = Field(min_length=1, max_length=128)


class LoginRequest(BaseModel):
    """Credentials to exchange for a token pair."""

    email: str = Field(min_length=3, max_length=320, examples=["operator@example.com"])
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    """The refresh token to rotate."""

    refresh_token: str = Field(min_length=1)


class LogoutRequest(BaseModel):
    """The refresh token to revoke. Omitting it still logs the caller out."""

    refresh_token: str | None = None


class TokenResponse(BaseModel):
    """A token pair. ``expires_in`` is the access token's lifetime in seconds."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int

    @classmethod
    def from_pair(cls, pair: TokenPair) -> TokenResponse:
        return cls(
            access_token=pair.access_token,
            refresh_token=pair.refresh_token,
            token_type=pair.token_type,
            expires_in=pair.expires_in,
        )


class UserResponse(BaseModel):
    """One account. The password hash and the refresh token never appear."""

    id: UUID
    email: str
    role: Role
    is_active: bool
    created_at: datetime

    @classmethod
    def from_domain(cls, user: User) -> UserResponse:
        return cls(
            id=user.id,
            email=user.email,
            role=user.role,
            is_active=user.is_active,
            created_at=user.created_at,
        )


class SetRoleRequest(BaseModel):
    """An admin assigning a role to an account."""

    role: Role


class UserListResponse(BaseModel):
    """Every account, oldest first."""

    users: list[UserResponse]
