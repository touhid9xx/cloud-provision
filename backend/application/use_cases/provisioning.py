"""Provisioning intake use cases: request, decide, read.

Intake is where policy lives: the resource type must be on the approved
module list and the stated monthly estimate must fit under the configured
cost cap, or the request is refused before anything is stored. Decisions
(admin-only at the route) write an audit entry in the same transaction;
re-deciding to the same outcome is an idempotent no-op.
"""

from __future__ import annotations

import asyncio
import math
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from backend.application.ports import TerraformExecutorPort, UnitOfWorkFactory
from backend.application.use_cases.events import MAX_LIST_LIMIT, MAX_SEARCH_LENGTH
from backend.domain.audit import AuditEntry
from backend.domain.exceptions import (
    CostCapExceededError,
    ResourceNotFoundError,
    TerraformExecutionError,
    UnsupportedResourceTypeError,
    ValidationError,
)
from backend.domain.provisioning import ProvisioningRequest, RequestStatus

Decision = Literal["approved", "rejected"]


@dataclass(frozen=True)
class ProvisioningPage:
    """One page of provisioning requests in a single status."""

    items: list[ProvisioningRequest]
    total: int
    limit: int
    offset: int
    status: RequestStatus


class CreateProvisioningRequest:
    """Store a new self-service ask after allowlist and cost-cap policy checks."""

    def __init__(
        self,
        *,
        uow_factory: UnitOfWorkFactory,
        approved_modules: Collection[str],
        monthly_cost_cap_dollars: float,
    ) -> None:
        self.uow_factory = uow_factory
        self.approved_modules = frozenset(approved_modules)
        self.monthly_cost_cap_dollars = monthly_cost_cap_dollars

    async def execute(
        self,
        *,
        requester_id: UUID,
        resource_type: str,
        region: str,
        name: str,
        config: Mapping[str, object],
        estimated_monthly_cost_dollars: float,
    ) -> ProvisioningRequest:
        if resource_type.strip() not in self.approved_modules:
            raise UnsupportedResourceTypeError(resource_type)
        if not math.isfinite(estimated_monthly_cost_dollars) or estimated_monthly_cost_dollars < 0:
            raise ValidationError("estimated_monthly_cost_dollars must be a finite number ≥ 0.")
        if estimated_monthly_cost_dollars > self.monthly_cost_cap_dollars:
            raise CostCapExceededError(
                "Estimate exceeds the monthly cap",
                estimated_monthly_cost_dollars=estimated_monthly_cost_dollars,
                monthly_cost_cap_dollars=self.monthly_cost_cap_dollars,
                resource_type=resource_type.strip(),
            )
        candidate = ProvisioningRequest.create(
            requester_id=requester_id,
            resource_type=resource_type,
            region=region,
            name=name,
            config=config,
            estimated_monthly_cost_cents=round(estimated_monthly_cost_dollars * 100),
        )
        async with self.uow_factory() as uow:
            await uow.provisioning.add(candidate)
            await uow.audit.add(
                AuditEntry.create(
                    actor_id=requester_id,
                    action="provisioning.requested",
                    subject_type="provisioning_request",
                    subject_id=candidate.id,
                    details={
                        "resource_type": candidate.resource_type,
                        "region": candidate.region,
                        "name": candidate.name,
                        "estimated_monthly_cost_cents": candidate.estimated_monthly_cost_cents,
                    },
                )
            )
            await uow.commit()
        return candidate


class DecideProvisioningRequest:
    """Approve or reject a pending request, audited; same decision is a no-op."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(
        self, *, request_id: UUID, decision: Decision, actor_id: UUID
    ) -> ProvisioningRequest:
        async with self.uow_factory() as uow:
            request = await uow.provisioning.by_id(request_id)
            if request is None:
                raise ResourceNotFoundError(f"Provisioning request {request_id} does not exist.")
            if request.status == decision:
                return request
            decided = request.decide(decision, actor_id=actor_id)
            await uow.provisioning.update(decided)
            await uow.audit.add(
                AuditEntry.create(
                    actor_id=actor_id,
                    action=f"provisioning.{decision}",
                    subject_type="provisioning_request",
                    subject_id=request.id,
                    details={"from_status": request.status, "to_status": decision},
                )
            )
            await uow.commit()
        return decided


class ListProvisioningRequests:
    """Requests in one status, newest first."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(
        self,
        *,
        status: RequestStatus = "pending_approval",
        limit: int = 50,
        offset: int = 0,
        q: str | None = None,
    ) -> ProvisioningPage:
        if not 1 <= limit <= MAX_LIST_LIMIT:
            raise ValidationError(f"limit must be between 1 and {MAX_LIST_LIMIT}.")
        if offset < 0:
            raise ValidationError("offset must not be negative.")
        normalized_q = q.strip() if q is not None else None
        if normalized_q == "":
            normalized_q = None
        if normalized_q is not None and len(normalized_q) > MAX_SEARCH_LENGTH:
            raise ValidationError(f"q must be at most {MAX_SEARCH_LENGTH} characters.")
        async with self.uow_factory() as uow:
            items = await uow.provisioning.list_by_status(
                status=status, limit=limit, offset=offset, q=normalized_q
            )
            total = await uow.provisioning.count_by_status(status=status, q=normalized_q)
        return ProvisioningPage(items=items, total=total, limit=limit, offset=offset, status=status)


#: One execution at a time (mirrors PROVISIONING_MAX_CONCURRENT=1): terraform
#: runs are heavy, and the executor workdirs are per-run scratch space.
_EXECUTION_LOCK = asyncio.Lock()


class ExecuteProvisioningRequest:
    """Run an approved request through the Terraform executor, end state audited.

    The status writes bracket the (slow, external) executor calls in their
    own short transactions; the executor itself runs with NO transaction
    open. Outcomes are recorded, not raised: a failed run returns the
    ``failed`` request with its reason, so operators see it in the UI.
    Re-executing a finished request is an idempotent no-op.
    """

    def __init__(self, *, uow_factory: UnitOfWorkFactory, executor: TerraformExecutorPort) -> None:
        self.uow_factory = uow_factory
        self.executor = executor

    async def execute(self, *, request_id: UUID, actor_id: UUID) -> ProvisioningRequest:
        async with _EXECUTION_LOCK:
            async with self.uow_factory() as uow:
                request = await uow.provisioning.by_id(request_id)
                if request is None:
                    raise ResourceNotFoundError(
                        f"Provisioning request {request_id} does not exist."
                    )
                if request.status in ("executed", "failed"):
                    return request
                starting = request.start_execution()
                await uow.provisioning.update(starting)
                await uow.audit.add(
                    AuditEntry.create(
                        actor_id=actor_id,
                        action="provisioning.executing",
                        subject_type="provisioning_request",
                        subject_id=request.id,
                    )
                )
                await uow.commit()
            try:
                await self.executor.plan(starting)
                output = await self.executor.apply(starting)
            except TerraformExecutionError as exc:
                reason = str(exc)
                return await self._finish(
                    request_id,
                    actor_id=actor_id,
                    success=False,
                    output=None,
                    reason=reason,
                    action="provisioning.failed",
                    details={"error": reason[:512]},
                )
            return await self._finish(
                request_id,
                actor_id=actor_id,
                success=True,
                output=output,
                reason=None,
                action="provisioning.executed",
                details={"output_tail": output[-512:]},
            )

    async def _finish(
        self,
        request_id: UUID,
        *,
        actor_id: UUID,
        success: bool,
        output: str | None,
        reason: str | None,
        action: str,
        details: Mapping[str, object],
    ) -> ProvisioningRequest:
        async with self.uow_factory() as uow:
            current = await uow.provisioning.by_id(request_id)
            if current is None:  # deleted mid-flight; nothing sensible to record into
                raise ResourceNotFoundError(f"Provisioning request {request_id} does not exist.")
            finished = current.complete_execution(success=success, output=output, reason=reason)
            await uow.provisioning.update(finished)
            await uow.audit.add(
                AuditEntry.create(
                    actor_id=actor_id,
                    action=action,
                    subject_type="provisioning_request",
                    subject_id=current.id,
                    details=dict(details),
                )
            )
            await uow.commit()
        return finished


class GetProvisioningRequest:
    """One request by id, or :class:`ResourceNotFoundError`."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self.uow_factory = uow_factory

    async def execute(self, *, request_id: UUID) -> ProvisioningRequest:
        async with self.uow_factory() as uow:
            request = await uow.provisioning.by_id(request_id)
        if request is None:
            raise ResourceNotFoundError(f"Provisioning request {request_id} does not exist.")
        return request
