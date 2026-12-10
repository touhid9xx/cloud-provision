"""Request and response shapes for enrichment and finding endpoints."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from backend.domain.audit import AuditEntry
from backend.domain.enrichment import Enrichment
from backend.domain.event import Severity
from backend.domain.finding import Finding, FindingStatus


class EnrichmentResponse(BaseModel):
    """What the enricher saw in one event."""

    id: UUID
    event_id: UUID
    enricher: str
    summary: str
    indicators: list[str]
    signals: list[str]
    risk_score: int
    created_at: datetime

    @classmethod
    def from_domain(cls, enrichment: Enrichment) -> EnrichmentResponse:
        return cls(
            id=enrichment.id,
            event_id=enrichment.event_id,
            enricher=enrichment.enricher,
            summary=enrichment.summary,
            indicators=list(enrichment.indicators),
            signals=list(enrichment.signals),
            risk_score=enrichment.risk_score,
            created_at=enrichment.created_at,
        )


class FindingResponse(BaseModel):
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
    def from_domain(cls, finding: Finding) -> FindingResponse:
        return cls(
            id=finding.id,
            event_id=finding.event_id,
            enrichment_id=finding.enrichment_id,
            title=finding.title,
            severity=finding.severity,
            description=finding.description,
            status=finding.status,
            created_at=finding.created_at,
        )


class FindingListResponse(BaseModel):
    """One page of findings plus the total across all pages."""

    findings: list[FindingResponse]
    total: int
    limit: int
    offset: int
    status: FindingStatus


class TriageRequest(BaseModel):
    """A requested finding status (forward moves only; see domain rules)."""

    status: FindingStatus


class AuditEntryResponse(BaseModel):
    """One audited action."""

    id: UUID
    actor_id: UUID
    action: str
    subject_type: str
    subject_id: UUID
    details: dict[str, object]
    created_at: datetime

    @classmethod
    def from_domain(cls, entry: AuditEntry) -> AuditEntryResponse:
        return cls(
            id=entry.id,
            actor_id=entry.actor_id,
            action=entry.action,
            subject_type=entry.subject_type,
            subject_id=entry.subject_id,
            details=dict(entry.details),
            created_at=entry.created_at,
        )


class AuditListResponse(BaseModel):
    """One page of audit entries plus the total across all pages."""

    entries: list[AuditEntryResponse]
    total: int
    limit: int
    offset: int


class AdvisoryResponse(BaseModel):
    """One LLM advisory suggestion for an event."""

    event_id: UUID
    model: str
    suggestion: str


class EnrichTriggerResponse(BaseModel):
    """Outcome of a manual enrichment trigger (idempotent)."""

    enrichment: EnrichmentResponse
    finding: FindingResponse | None
    created: bool
