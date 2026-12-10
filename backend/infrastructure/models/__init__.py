"""ORM models. Importing this package registers every table with ``Base.metadata``."""

from __future__ import annotations

from backend.infrastructure.models.base import Base
from backend.infrastructure.models.event import EventModel
from backend.infrastructure.models.outbox import OutboxMessageModel
from backend.infrastructure.models.user import UserModel

__all__ = ["Base", "EventModel", "OutboxMessageModel", "UserModel"]
