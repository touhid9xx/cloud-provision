"""Escalation: a finding handed to a wider responder audience.

Escalations are created deliberately (usually from a triaged finding) with a
human-written reason. Lifecycle mirrors findings: open → acknowledged →
closed, forward-only, with ``resolved_at`` stamped when closed.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from backend.domain.event import Severity
from backend.domain.exceptions import ValidationError

EscalationStatus = Literal["open", "acknowledged", "closed"]

#: Every status an escalation may hold.
ESCALATION_STATUSES: tuple[EscalationStatus, ...] = ("open", "acknowledged", "closed")

_ALLOWED_TRANSITIONS: dict[EscalationStatus, frozenset[EscalationStatus]] = {
    "open": frozenset({"acknowledged", "closed"}),
    "acknowledged": frozenset({"closed"}),
    "closed": frozenset(),
}

_MAX_REASON_LENGTH = 1024


@dataclass(frozen=True, slots=True)
class Escalation:
    """One escalated finding awaiting wider response."""

    id: UUID
    finding_id: UUID
    event_id: UUID
    reason: str
    severity: Severity
    status: EscalationStatus
    created_at: datetime
    resolved_at: datetime | None

    @classmethod
    def create(
        cls,
        *,
        finding_id: UUID,
        event_id: UUID,
        reason: str,
        severity: Severity,
        now: datetime | None = None,
    ) -> Escalation:
        """Build a fresh ``open`` escalation, or raise :class:`ValidationError`."""
        reason_text = reason.strip()
        if not reason_text:
            raise ValidationError("reason must not be empty.")
        if len(reason_text) > _MAX_REASON_LENGTH:
            raise ValidationError(f"reason must be at most {_MAX_REASON_LENGTH} characters.")
        return cls(
            id=uuid4(),
            finding_id=finding_id,
            event_id=event_id,
            reason=reason_text,
            severity=severity,
            status="open",
            created_at=now if now is not None else datetime.now(UTC),
            resolved_at=None,
        )

    def with_status(self, status: EscalationStatus, *, now: datetime | None = None) -> Escalation:
        """Return the escalation moved forward to ``status`` (closed stamps resolution)."""
        if status not in _ALLOWED_TRANSITIONS[self.status]:
            raise ValidationError(
                f"Cannot move an escalation from {self.status} to {status}.",
                details={"from_status": self.status, "to_status": status},
            )
        resolved_at = self.resolved_at
        if status == "closed":
            resolved_at = now if now is not None else datetime.now(UTC)
        return replace(self, status=status, resolved_at=resolved_at)
