"""AuditEntry: one recorded action by one actor against one subject.

Written for accountability actions that must never be silent - starting with
finding triage transitions (B6). Entries are append-only by convention: the
repository port exposes ``add`` and reads, never update or delete.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from backend.domain.exceptions import ValidationError

_MAX_ACTION_LENGTH = 128
_MAX_SUBJECT_TYPE_LENGTH = 64


@dataclass(frozen=True, slots=True)
class AuditEntry:
    """One audited action."""

    id: UUID
    actor_id: UUID
    action: str
    subject_type: str
    subject_id: UUID
    details: Mapping[str, object]
    created_at: datetime

    @classmethod
    def create(
        cls,
        *,
        actor_id: UUID,
        action: str,
        subject_type: str,
        subject_id: UUID,
        details: Mapping[str, object] | None = None,
        now: datetime | None = None,
    ) -> AuditEntry:
        """Build one entry, or raise :class:`ValidationError`."""
        action_text = action.strip()
        if not action_text:
            raise ValidationError("action must not be empty.")
        if len(action_text) > _MAX_ACTION_LENGTH:
            raise ValidationError(f"action must be at most {_MAX_ACTION_LENGTH} characters.")
        subject_text = subject_type.strip()
        if not subject_text:
            raise ValidationError("subject_type must not be empty.")
        if len(subject_text) > _MAX_SUBJECT_TYPE_LENGTH:
            raise ValidationError(
                f"subject_type must be at most {_MAX_SUBJECT_TYPE_LENGTH} characters."
            )
        return cls(
            id=uuid4(),
            actor_id=actor_id,
            action=action_text,
            subject_type=subject_text,
            subject_id=subject_id,
            details=dict(details or {}),
            created_at=now if now is not None else datetime.now(UTC),
        )
