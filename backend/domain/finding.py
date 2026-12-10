"""Finding: a potential incident derived from an enriched event.

A finding is the pipeline's first judgement call: "this event looks like it
warrants a human". Enrichment (which may find nothing actionable) always
records what it saw; findings are created only when the risk score crosses
the threshold in ``domain.enrichment``.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from backend.domain.event import Severity
from backend.domain.exceptions import ValidationError

FindingStatus = Literal["open", "acknowledged", "closed"]

#: Every status a finding may hold, in lifecycle order.
FINDING_STATUSES: tuple[FindingStatus, ...] = ("open", "acknowledged", "closed")

#: Legal forward moves. ``closed`` is terminal; nothing moves backwards.
_ALLOWED_TRANSITIONS: dict[FindingStatus, frozenset[FindingStatus]] = {
    "open": frozenset({"acknowledged", "closed"}),
    "acknowledged": frozenset({"closed"}),
    "closed": frozenset(),
}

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

    def with_status(self, status: FindingStatus) -> Finding:
        """Return the finding moved to ``status``, or raise :class:`ValidationError`.

        Only forward moves are legal (open → acknowledged/closed,
        acknowledged → closed). Re-requesting the current status is the
        caller's idempotency concern; here it is simply illegal, as is any
        move out of ``closed``.
        """
        if status not in _ALLOWED_TRANSITIONS[self.status]:
            raise ValidationError(
                f"Cannot move a finding from {self.status} to {status}.",
                details={"from_status": self.status, "to_status": status},
            )
        return replace(self, status=status)
