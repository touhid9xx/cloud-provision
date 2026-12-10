"""Finding: a potential incident derived from an enriched event.

A finding is the pipeline's first judgement call: "this event looks like it
warrants a human". Enrichment (which may find nothing actionable) always
records what it saw; findings are created only when the risk score crosses
the threshold in ``domain.enrichment``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from backend.domain.event import Severity
from backend.domain.exceptions import ValidationError

FindingStatus = Literal["open", "acknowledged", "closed"]

#: Every status a finding may hold, in lifecycle order.
FINDING_STATUSES: tuple[FindingStatus, ...] = ("open", "acknowledged", "closed")

_MAX_TITLE_LENGTH = 512
_MAX_DESCRIPTION_LENGTH = 2048


@dataclass(frozen=True, slots=True)
class Finding:
    """One potential incident awaiting triage."""

    id: UUID
    event_id: UUID
    enrichment_id: UUID
    title: str
    severity: Severity
    description: str
    status: FindingStatus
    created_at: datetime

    @classmethod
    def create(
        cls,
        *,
        event_id: UUID,
        enrichment_id: UUID,
        title: str,
        severity: Severity,
        description: str,
        now: datetime | None = None,
    ) -> Finding:
        """Build a fresh ``open`` finding, or raise :class:`ValidationError`."""
        title_text = title.strip()
        if not title_text:
            raise ValidationError("title must not be empty.")
        return cls(
            id=uuid4(),
            event_id=event_id,
            enrichment_id=enrichment_id,
            title=title_text[:_MAX_TITLE_LENGTH],
            severity=severity,
            description=description.strip()[:_MAX_DESCRIPTION_LENGTH],
            status="open",
            created_at=now if now is not None else datetime.now(UTC),
        )
