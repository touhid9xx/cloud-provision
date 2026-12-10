"""SQLAlchemy repository for provisioning requests.

Skeleton: the query and command methods arrive with the provisioning feature in a later stage.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession


class SqlAlchemyProvisioningRepository:
    """Bound to the Unit of Work's session. Never opens a session, never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
