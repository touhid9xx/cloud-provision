"""ProvisioningRequest: a self-service ask that must survive approval first.

B7 scope is intake + approval only: the request records what was asked for
(type, region, name, config), what it is expected to cost per month (integer
cents - money never rides in floats past the API boundary), and who decided.
Execution against Terraform/Floci arrives in the infrastructure stages; the
``approved`` state is the hand-off point, this module never executes anything.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from backend.domain.exceptions import ValidationError

RequestStatus = Literal[
    "pending_approval", "approved", "rejected", "executing", "executed", "failed"
]

#: Every status a provisioning request may hold, in lifecycle order.
REQUEST_STATUSES: tuple[RequestStatus, ...] = (
    "pending_approval",
    "approved",
    "rejected",
    "executing",
    "executed",
    "failed",
)

MAX_OUTPUT_LENGTH = 4096
MAX_FAILURE_REASON_LENGTH = 1024

_REGION_PATTERN = re.compile(r"^[a-z]{2}-[a-z]+-\d$")
_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")

_MAX_RESOURCE_TYPE_LENGTH = 64
_MAX_NAME_LENGTH = 64


@dataclass(frozen=True, slots=True)
class ProvisioningRequest:
    """One self-service provisioning ask and its approval state."""

    id: UUID
    requester_id: UUID
    resource_type: str
    region: str
    name: str
    config: Mapping[str, object]
    estimated_monthly_cost_cents: int
    status: RequestStatus
    created_at: datetime
    decided_by: UUID | None
    decided_at: datetime | None
    execution_started_at: datetime | None = None
    execution_finished_at: datetime | None = None
    execution_output: str | None = None
    failure_reason: str | None = None

    @classmethod
    def create(
        cls,
        *,
        requester_id: UUID,
        resource_type: str,
        region: str,
        name: str,
        config: Mapping[str, object],
        estimated_monthly_cost_cents: int,
        now: datetime | None = None,
    ) -> ProvisioningRequest:
        """Build a fresh ``pending_approval`` request, or raise :class:`ValidationError`."""
        type_text = resource_type.strip()
        if not type_text:
            raise ValidationError("resource_type must not be empty.")
        if len(type_text) > _MAX_RESOURCE_TYPE_LENGTH:
            raise ValidationError(
                f"resource_type must be at most {_MAX_RESOURCE_TYPE_LENGTH} characters."
            )
        region_text = region.strip()
        if not _REGION_PATTERN.fullmatch(region_text):
            raise ValidationError(f"{region_text!r} is not a region like 'us-east-1'.")
        name_text = name.strip()
        if not (3 <= len(name_text) <= _MAX_NAME_LENGTH) or not _NAME_PATTERN.fullmatch(name_text):
            raise ValidationError(
                "name must be 3-64 chars of lowercase letters, digits and single hyphens, "
                "starting with a letter."
            )
        if (
            isinstance(estimated_monthly_cost_cents, bool)
            or not isinstance(estimated_monthly_cost_cents, int)
            or estimated_monthly_cost_cents < 0
        ):
            raise ValidationError("estimated_monthly_cost_cents must be a non-negative integer.")
        return cls(
            id=uuid4(),
            requester_id=requester_id,
            resource_type=type_text,
            region=region_text,
            name=name_text,
            config=dict(config),
            estimated_monthly_cost_cents=estimated_monthly_cost_cents,
            status="pending_approval",
            created_at=now if now is not None else datetime.now(UTC),
            decided_by=None,
            decided_at=None,
        )

    def decide(
        self,
        decision: Literal["approved", "rejected"],
        *,
        actor_id: UUID,
        now: datetime | None = None,
    ) -> ProvisioningRequest:
        """Return the request decided by ``actor_id``; only pending requests can be decided."""
        if self.status != "pending_approval":
            raise ValidationError(
                f"Request already decided as {self.status}; it cannot move to {decision}.",
                details={"from_status": self.status, "to_status": decision},
            )
        return ProvisioningRequest(
            id=self.id,
            requester_id=self.requester_id,
            resource_type=self.resource_type,
            region=self.region,
            name=self.name,
            config=self.config,
            estimated_monthly_cost_cents=self.estimated_monthly_cost_cents,
            status=decision,
            created_at=self.created_at,
            decided_by=actor_id,
            decided_at=now if now is not None else datetime.now(UTC),
        )

    def start_execution(self, *, now: datetime | None = None) -> ProvisioningRequest:
        """Return the request as ``executing``; only approved requests may start."""
        if self.status != "approved":
            raise ValidationError(
                f"Request in status {self.status} cannot start execution; it must be approved.",
                details={"from_status": self.status, "to_status": "executing"},
            )
        return replace(
            self,
            status="executing",
            execution_started_at=now if now is not None else datetime.now(UTC),
        )

    def complete_execution(
        self,
        *,
        success: bool,
        output: str | None = None,
        reason: str | None = None,
        now: datetime | None = None,
    ) -> ProvisioningRequest:
        """Return the finished request: ``executed`` on success, ``failed`` otherwise."""
        if self.status != "executing":
            raise ValidationError(
                f"Request in status {self.status} cannot complete execution; "
                "it must be executing.",
                details={"from_status": self.status},
            )
        moment = now if now is not None else datetime.now(UTC)
        if success:
            return replace(
                self,
                status="executed",
                execution_finished_at=moment,
                execution_output=(output or "")[-MAX_OUTPUT_LENGTH:] or None,
                failure_reason=None,
            )
        return replace(
            self,
            status="failed",
            execution_finished_at=moment,
            execution_output=(output or "")[-MAX_OUTPUT_LENGTH:] or None,
            failure_reason=(reason or "execution failed")[:MAX_FAILURE_REASON_LENGTH],
        )
