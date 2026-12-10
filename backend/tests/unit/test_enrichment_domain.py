"""Enrichment rules: signal scoring, indicators, finding derivation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from backend.domain.enrichment import enrich_event
from backend.domain.event import SecurityEvent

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
        "occurred_at": NOW - timedelta(minutes=10),
        "received_at": NOW,
        "payload": {},
    }
    fields.update(overrides)
    return SecurityEvent.create(**fields)  # type: ignore[arg-type]


def test_risky_payload_scores_high_and_derives_a_critical_finding() -> None:
    enrichment, finding = enrich_event(
        make_event(payload={"mfa_present": False, "failed_attempts": 7, "ip_is_new": True}),
        now=NOW,
    )

    # 30 (mfa) + 20 (failures) + 20 (unseen ip) + 15 (unauthorized) + 15 (high) = 100 capped.
    assert enrichment.risk_score == 100
    assert "mfa_absent" in enrichment.signals
    assert "repeated_auth_failures" in enrichment.signals
    assert finding is not None
    assert finding.severity == "critical"
    assert finding.status == "open"
    assert finding.title.startswith("Potential incident:")


def test_a_quiet_event_scores_zero_without_a_finding() -> None:
    enrichment, finding = enrich_event(
        make_event(event_type="health_check", severity="info", payload={}), now=NOW
    )

    assert enrichment.risk_score == 0
    assert enrichment.signals == ()
    assert finding is None


def test_the_threshold_boundary_derives_a_medium_finding() -> None:
    # 30 (mfa) + 15 (unauthorized) + 5 (medium) = 50 -> finding at medium.
    enrichment, finding = enrich_event(
        make_event(severity="medium", payload={"mfa_present": False}), now=NOW
    )

    assert enrichment.risk_score == 50
    assert finding is not None
    assert finding.severity == "medium"


def test_below_the_threshold_there_is_no_finding() -> None:
    # 15 (unauthorized) + 5 (medium) = 20 < 40.
    enrichment, finding = enrich_event(make_event(severity="medium", payload={}), now=NOW)

    assert enrichment.risk_score == 20
    assert finding is None


def test_indicators_are_extracted_from_payload_strings() -> None:
    enrichment, _ = enrich_event(
        make_event(
            payload={
                "ip": "203.0.113.9",
                "contact": "Alice@Example.com",
                "user": "alice",
                "nested": {"src": "198.51.100.4"},
            }
        ),
        now=NOW,
    )

    assert "ip:203.0.113.9" in enrichment.indicators
    assert "ip:198.51.100.4" in enrichment.indicators
    assert "email:alice@example.com" in enrichment.indicators
    assert "user:alice" in enrichment.indicators


def test_a_single_failed_attempt_is_a_weak_signal() -> None:
    enrichment, finding = enrich_event(
        make_event(event_type="probe", severity="low", payload={"failed_attempts": 1}), now=NOW
    )

    assert enrichment.risk_score == 5
    assert finding is None
