"""SQLAlchemy repository for transactional outbox rows.

Skeleton: the query and command methods arrive with the outbox relay in a later stage.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession


class SqlAlchemyOutboxRepository:
    """Bound to the Unit of Work's session. Never opens a session, never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
