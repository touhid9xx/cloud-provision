"""SecurityEvent construction rules: trimming, severity, timezone discipline."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID

import pytest

from backend.domain.event import SEVERITIES, SecurityEvent, Severity
from backend.domain.exceptions import ValidationError

TENANT = UUID("00000000-0000-0000-0000-000000000001")
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def make_event(**overrides: object) -> SecurityEvent:
    fields: dict[str, object] = {
        "tenant_id": TENANT,
        "source": "guardduty",
        "external_id": "evt-1",
        "event_type": "unauthorized_api_call",
        "severity": "high",
        "title": "Console login without MFA",
        "occurred_at": NOW - timedelta(minutes=30),
        "received_at": NOW,
    }
    fields.update(overrides)
    return SecurityEvent.create(**fields)  # type: ignore[arg-type]


def test_create_trims_text_and_starts_received() -> None:
    event = make_event(source="  guardduty  ", summary="   ")

    assert event.source == "guardduty"
    assert event.summary is None
    assert event.status == "received"
    assert event.received_at == NOW


def test_the_payload_is_copied_not_aliased() -> None:
    payload: dict[str, object] = {"user": "alice"}

    event = make_event(payload=payload)
    payload["user"] = "mallory"

    assert event.payload == {"user": "alice"}


def test_dedup_key_is_tenant_source_and_external_id() -> None:
    assert make_event().dedup_key() == (TENANT, "guardduty", "evt-1")


@pytest.mark.parametrize("field", ["source", "external_id", "event_type", "title"])
def test_blank_required_text_is_refused(field: str) -> None:
    with pytest.raises(ValidationError):
        make_event(**{field: "   "})


def test_an_unknown_severity_is_refused() -> None:
    with pytest.raises(ValidationError):
        make_event(severity=cast(Severity, "catastrophic"))


def test_every_recognised_severity_is_accepted() -> None:
    for severity in SEVERITIES:
        assert make_event(severity=severity).severity == severity


def test_a_naive_occurred_at_is_refused() -> None:
    with pytest.raises(ValidationError, match="timezone"):
        make_event(occurred_at=datetime(2026, 12, 10, 11, 0))


def test_an_event_far_in_the_future_is_refused() -> None:
    with pytest.raises(ValidationError, match="future"):
        make_event(occurred_at=NOW + timedelta(hours=1))


def test_a_small_clock_skew_is_tolerated() -> None:
    event = make_event(occurred_at=NOW + timedelta(minutes=2))

    assert event.occurred_at > event.received_at
