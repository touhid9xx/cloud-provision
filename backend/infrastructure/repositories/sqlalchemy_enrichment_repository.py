"""SQLAlchemy repository for enrichment results.

Skeleton: the query and command methods arrive with the entities in a later stage.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession


class SqlAlchemyEnrichmentRepository:
    """Bound to the Unit of Work's session. Never opens a session, never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
