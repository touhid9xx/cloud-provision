"""Enrichment rules: deterministic signals read straight from the payload.

B5 enrichment is deliberately boring and transparent - no external lookups,
no LLM (that arrives as advisory-only B9). Each rule that fires contributes
named points to a 0-100 risk score and is recorded in ``signals``, so the
stored enrichment always explains itself. Indicators (IPs, emails, users)
are pulled from payload strings verbatim.

``enrich_event`` is pure: same event in, same enrichment (and finding, when
the score crosses ``FINDING_THRESHOLD``) out.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from backend.domain.event import SecurityEvent, Severity
from backend.domain.finding import Finding

ENRICHER_NAME = "payload-signals/v1"

#: At or above this risk score an event becomes a finding.
FINDING_THRESHOLD = 40

_EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_IPV4_PATTERN = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

_SEVERITY_POINTS: dict[Severity, int] = {
    "critical": 25,
    "high": 15,
    "medium": 5,
    "low": 0,
    "info": 0,
}

_SEVERITY_RANK: dict[Severity, int] = {
    "info": 0,
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
}


@dataclass(frozen=True, slots=True)
class Enrichment:
    """What the enricher saw in one event, and how risky it scored."""

    id: UUID
    event_id: UUID
    enricher: str
    summary: str
    indicators: tuple[str, ...]
    signals: tuple[str, ...]
    risk_score: int
    created_at: datetime


def _payload_strings(payload: object) -> list[str]:
    """Top-level (and one nested level of) string values from a payload."""
    values: list[str] = []
    if isinstance(payload, dict):
        for value in payload.values():
            if isinstance(value, str):
                values.append(value)
            elif isinstance(value, dict):
                values.extend(item for item in value.values() if isinstance(item, str))
    return values


def _indicators(event: SecurityEvent) -> tuple[str, ...]:
    found: list[str] = []
    for text in _payload_strings(event.payload):
        for email in _EMAIL_PATTERN.findall(text):
            indicator = f"email:{email.lower()}"
            if indicator not in found:
                found.append(indicator)
        for ip in _IPV4_PATTERN.findall(text):
            indicator = f"ip:{ip}"
            if indicator not in found:
                found.append(indicator)
    for key in ("user", "username"):
        value = event.payload.get(key)
        if isinstance(value, str) and value.strip():
            indicator = f"user:{value.strip()}"
            if indicator not in found:
                found.append(indicator)
    return tuple(found)


def _score_severity(score: int) -> Severity:
    if score >= 80:
        return "critical"
    if score >= 60:
        return "high"
    if score >= FINDING_THRESHOLD:
        return "medium"
    return "low"


def enrich_event(
    event: SecurityEvent, *, now: datetime | None = None
) -> tuple[Enrichment, Finding | None]:
    """Score one event's payload signals; derive a finding past the threshold."""
    payload = event.payload
    signals: list[tuple[str, int]] = []

    if payload.get("mfa_present") is False or payload.get("mfa") is False:
        signals.append(("mfa_absent", 30))
    if payload.get("ip_is_new") is True:
        signals.append(("unseen_ip", 20))
    failed_attempts = payload.get("failed_attempts")
    if isinstance(failed_attempts, int) and not isinstance(failed_attempts, bool):
        if failed_attempts >= 5:
            signals.append(("repeated_auth_failures", 20))
        elif failed_attempts >= 1:
            signals.append(("repeated_auth_failures", 5))
    user_agent = payload.get("user_agent")
    if isinstance(user_agent, str) and any(
        marker in user_agent.lower() for marker in ("bot", "scanner", "crawler", "curl/")
    ):
        signals.append(("automation_user_agent", 15))
    if "unauthor" in event.event_type.lower():
        signals.append(("unauthorized_event_type", 15))
    severity_points = _SEVERITY_POINTS[event.severity]
    if severity_points:
        signals.append((f"reported_severity_{event.severity}", severity_points))

    score = min(100, sum(points for _, points in signals))
    signal_names = tuple(name for name, _ in signals)
    summary = (
        f"{len(signal_names)} risk signal(s) matched "
        f"({', '.join(signal_names) or 'none'}); risk score {score}/100."
    )
    moment = now if now is not None else datetime.now(UTC)
    enrichment = Enrichment(
        id=uuid4(),
        event_id=event.id,
        enricher=ENRICHER_NAME,
        summary=summary,
        indicators=_indicators(event),
        signals=signal_names,
        risk_score=score,
        created_at=moment,
    )

    finding: Finding | None = None
    if score >= FINDING_THRESHOLD:
        derived = _score_severity(score)
        severity: Severity = (
            event.severity if _SEVERITY_RANK[event.severity] >= _SEVERITY_RANK[derived] else derived
        )
        finding = Finding.create(
            event_id=event.id,
            enrichment_id=enrichment.id,
            title=f"Potential incident: {event.title}",
            severity=severity,
            description=summary,
            now=moment,
        )
    return enrichment, finding
