"""The users repository over SQLAlchemy.

It reads and writes rows inside the Unit of Work's session and never commits,
never rolls back and never opens a session of its own: the commit point
belongs to the use case.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import cast
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.exceptions import ResourceNotFoundError
from backend.domain.user import ROLES, Role, User
from backend.infrastructure.models.user import UserModel


class SqlAlchemyUserRepository:
    """``UserRepositoryPort`` bound to one open session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, user: User) -> None:
        self._session.add(_to_model(user))

    async def by_email(self, email: str) -> User | None:
        result = await self._session.execute(select(UserModel).where(UserModel.email == email))
        model = result.scalar_one_or_none()
        return None if model is None else _to_domain(model)

    async def by_id(self, user_id: UUID) -> User | None:
        result = await self._session.execute(select(UserModel).where(UserModel.id == user_id))
        model = result.scalar_one_or_none()
        return None if model is None else _to_domain(model)

    async def update(self, user: User) -> None:
        model = await self._session.get(UserModel, user.id)
        if model is None:
            raise ResourceNotFoundError(f"Account {user.id} does not exist.")
        _apply(model, user)

    async def count(self) -> int:
        result = await self._session.execute(select(func.count()).select_from(UserModel))
        return int(result.scalar_one())

    async def all(self) -> list[User]:
        result = await self._session.execute(select(UserModel).order_by(UserModel.created_at))
        return [_to_domain(model) for model in result.scalars()]


def _to_model(user: User) -> UserModel:
    return UserModel(
        id=user.id,
        email=user.email,
        password_hash=user.password_hash,
        role=user.role,
        is_active=user.is_active,
        refresh_jti=user.refresh_jti,
        refresh_expires_at=user.refresh_expires_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _apply(model: UserModel, user: User) -> None:
    """Copy the aggregate's current state onto its row (the aggregate is frozen)."""
    model.email = user.email
    model.password_hash = user.password_hash
    model.role = user.role
    model.is_active = user.is_active
    model.refresh_jti = user.refresh_jti
    model.refresh_expires_at = user.refresh_expires_at
    model.updated_at = user.updated_at


def _to_domain(model: UserModel) -> User:
    return User(
        id=model.id,
        email=model.email,
        password_hash=model.password_hash,
        role=_role(model.role),
        is_active=model.is_active,
        created_at=_aware(model.created_at),
        updated_at=_aware(model.updated_at),
        refresh_jti=model.refresh_jti,
        refresh_expires_at=_aware_or_none(model.refresh_expires_at),
    )


def _role(value: str) -> Role:
    """Narrow the stored role to the ``Role`` literal, refusing a corrupt row."""
    if value not in ROLES:
        raise RuntimeError(f"Account row holds {value!r}, which is not a role.")
    return cast(Role, value)


def _aware(value: datetime) -> datetime:
    """Attach UTC to a naive timestamp: SQLite stores no timezone offset."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _aware_or_none(value: datetime | None) -> datetime | None:
    return None if value is None else _aware(value)
