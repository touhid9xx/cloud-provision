"""ORM models. Importing this package registers every table with ``Base.metadata``."""

from __future__ import annotations

from backend.infrastructure.models.audit import AuditEntryModel
from backend.infrastructure.models.base import Base
from backend.infrastructure.models.enrichment import EnrichmentModel
from backend.infrastructure.models.escalation import EscalationModel
from backend.infrastructure.models.event import EventModel
from backend.infrastructure.models.finding import FindingModel
from backend.infrastructure.models.outbox import OutboxMessageModel
from backend.infrastructure.models.provisioning import ProvisioningRequestModel
from backend.infrastructure.models.user import UserModel

__all__ = [
    "AuditEntryModel",
    "Base",
    "EnrichmentModel",
    "EscalationModel",
    "EventModel",
    "FindingModel",
    "OutboxMessageModel",
    "ProvisioningRequestModel",
    "UserModel",
]
