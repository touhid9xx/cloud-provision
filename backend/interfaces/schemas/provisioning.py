"""Request and response shapes for provisioning intake and escalations."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from backend.domain.escalation import Escalation, EscalationStatus
from backend.domain.event import Severity
from backend.domain.provisioning import ProvisioningRequest, RequestStatus

Decision = Literal["approved", "rejected"]


class CreateProvisioningRequestRequest(BaseModel):
    """A self-service ask. The estimate is stated in dollars; stored as cents."""

    resource_type: str = Field(min_length=1, max_length=64, examples=["vpc"])
    region: str = Field(min_length=1, max_length=32, examples=["us-east-1"])
    name: str = Field(min_length=3, max_length=64, examples=["team-sandbox-vpc"])
    config: dict[str, object] = Field(default_factory=dict)
    estimated_monthly_cost_dollars: float = Field(ge=0, examples=[120.50])


class DecideRequest(BaseModel):
    """An approval decision on a pending request."""

    decision: Decision


class ProvisioningRequestResponse(BaseModel):
    """One provisioning request with its approval state."""

    id: UUID
    requester_id: UUID
    resource_type: str
    region: str
    name: str
    config: dict[str, object]
    estimated_monthly_cost_cents: int
    estimated_monthly_cost_dollars: float
    status: RequestStatus
    created_at: datetime
    decided_by: UUID | None
    decided_at: datetime | None
    execution_started_at: datetime | None
    execution_finished_at: datetime | None
    execution_output: str | None
    failure_reason: str | None

    @classmethod
    def from_domain(cls, request: ProvisioningRequest) -> ProvisioningRequestResponse:
        return cls(
            id=request.id,
            requester_id=request.requester_id,
            resource_type=request.resource_type,
            region=request.region,
            name=request.name,
            config=dict(request.config),
            estimated_monthly_cost_cents=request.estimated_monthly_cost_cents,
            estimated_monthly_cost_dollars=request.estimated_monthly_cost_cents / 100,
            status=request.status,
            created_at=request.created_at,
            decided_by=request.decided_by,
            decided_at=request.decided_at,
            execution_started_at=request.execution_started_at,
            execution_finished_at=request.execution_finished_at,
            execution_output=request.execution_output,
            failure_reason=request.failure_reason,
        )


class ProvisioningListResponse(BaseModel):
    """One page of provisioning requests plus the total across all pages."""

    requests: list[ProvisioningRequestResponse]
    total: int
    limit: int
    offset: int
    status: RequestStatus


class EscalateRequest(BaseModel):
    """Why this finding is being handed to a wider audience."""

    reason: str = Field(min_length=1, max_length=1024, examples=["Needs IR lead review"])


class EscalationStatusRequest(BaseModel):
    """A requested escalation status (forward moves only)."""

    status: EscalationStatus


class EscalationResponse(BaseModel):
    """One escalated finding."""

    id: UUID
    finding_id: UUID
    event_id: UUID
    reason: str
    severity: Severity
    status: EscalationStatus
    created_at: datetime
    resolved_at: datetime | None

    @classmethod
    def from_domain(cls, escalation: Escalation) -> EscalationResponse:
        return cls(
            id=escalation.id,
            finding_id=escalation.finding_id,
            event_id=escalation.event_id,
            reason=escalation.reason,
            severity=escalation.severity,
            status=escalation.status,
            created_at=escalation.created_at,
            resolved_at=escalation.resolved_at,
        )


class EscalationListResponse(BaseModel):
    """One page of escalations plus the total across all pages."""

    escalations: list[EscalationResponse]
    total: int
    limit: int
    offset: int
    status: EscalationStatus
