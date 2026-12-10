"""SQLAlchemy repository for users.

Skeleton: the query and command methods arrive with the auth feature in a later stage.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession


class SqlAlchemyUserRepository:
    """Bound to the Unit of Work's session. Never opens a session, never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
