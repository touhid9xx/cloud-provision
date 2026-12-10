"""SecurityEvent: one captured security observation, before any enrichment.

Pure Python. The event is the pipeline's input record: a producer (HTTP ingest
or the Kafka consumer) describes what happened, where and when; everything
downstream (dedup beyond the natural key, enrichment, triage) is a later stage
reading this row.

Identity for dedup is the natural key ``(tenant_id, source, external_id)``:
producers retry, brokers redeliver, and replays must not create second copies.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from backend.domain.exceptions import ValidationError

Severity = Literal["info", "low", "medium", "high", "critical"]

#: Every severity the pipeline recognises, least to most severe.
SEVERITIES: tuple[Severity, ...] = ("info", "low", "medium", "high", "critical")

#: Lifecycle states, in pipeline order. B3 receives events; B5 enrichment
#: moves them to ``enriched``; triage (later stage) moves them to ``triaged``.
EventStatus = Literal["received", "enriched", "triaged"]

#: Every lifecycle state, in order.
EVENT_STATUSES: tuple[EventStatus, ...] = ("received", "enriched", "triaged")

#: Topic the outbox relay publishes stored-event notifications to (B4/B5).
EVENT_RECEIVED_TOPIC = "security.events.received"

_MAX_SOURCE_LENGTH = 128
_MAX_EXTERNAL_ID_LENGTH = 256
_MAX_EVENT_TYPE_LENGTH = 128
_MAX_TITLE_LENGTH = 512
_MAX_SUMMARY_LENGTH = 2048

#: Producers' clocks may run slightly ahead; anything further is a data error.
_MAX_FUTURE_SKEW = timedelta(minutes=5)


def _required_text(value: str, field: str, max_length: int) -> str:
    text = value.strip()
    if not text:
        raise ValidationError(f"{field} must not be empty.")
    if len(text) > max_length:
        raise ValidationError(f"{field} must be at most {max_length} characters.")
    return text


def _optional_text(value: str | None, field: str, max_length: int) -> str | None:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if len(text) > max_length:
        raise ValidationError(f"{field} must be at most {max_length} characters.")
    return text


@dataclass(frozen=True, slots=True)
class SecurityEvent:
    """One received security event.

    ``payload`` is the producer's own JSON detail, kept verbatim (shallow-copied
    on creation). It is data, not authority: downstream stages may read it but
    the typed fields above are what the pipeline reasons about.
    """

    id: UUID
    tenant_id: UUID
    source: str
    external_id: str
    event_type: str
    severity: Severity
    title: str
    summary: str | None
    occurred_at: datetime
    received_at: datetime
    status: EventStatus
    payload: Mapping[str, object]

    @classmethod
    def create(
        cls,
        *,
        tenant_id: UUID,
        source: str,
        external_id: str,
        event_type: str,
        severity: Severity,
        title: str,
        summary: str | None = None,
        occurred_at: datetime,
        payload: Mapping[str, object] | None = None,
        received_at: datetime | None = None,
    ) -> SecurityEvent:
        """Build a freshly received event, or raise :class:`ValidationError`."""
        if not isinstance(tenant_id, UUID):
            raise ValidationError("tenant_id must be a UUID.")
        if severity not in SEVERITIES:
            raise ValidationError(f"{severity!r} is not a severity the pipeline recognises.")
        if occurred_at.utcoffset() is None:
            raise ValidationError("occurred_at must carry a timezone offset (use UTC 'Z').")
        received = received_at if received_at is not None else datetime.now(UTC)
        if received.utcoffset() is None:
            raise ValidationError("received_at must carry a timezone offset (use UTC 'Z').")
        if occurred_at > received + _MAX_FUTURE_SKEW:
            raise ValidationError("occurred_at is more than 5 minutes in the future.")
        return cls(
            id=uuid4(),
            tenant_id=tenant_id,
            source=_required_text(source, "source", _MAX_SOURCE_LENGTH),
            external_id=_required_text(external_id, "external_id", _MAX_EXTERNAL_ID_LENGTH),
            event_type=_required_text(event_type, "event_type", _MAX_EVENT_TYPE_LENGTH),
            severity=severity,
            title=_required_text(title, "title", _MAX_TITLE_LENGTH),
            summary=_optional_text(summary, "summary", _MAX_SUMMARY_LENGTH),
            occurred_at=occurred_at,
            received_at=received,
            status="received",
            payload=dict(payload or {}),
        )

    def with_status(self, status: EventStatus) -> SecurityEvent:
        """Return the same event moved to a later pipeline stage."""
        return replace(self, status=status)

    def dedup_key(self) -> tuple[UUID, str, str]:
        """The natural key producers retry under: ``(tenant_id, source, external_id)``."""
        return (self.tenant_id, self.source, self.external_id)
