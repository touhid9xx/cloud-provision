"""Escalation endpoints: hand findings to a wider audience, track to close.

* ``POST /findings/{finding_id}/escalate`` - open an escalation (admin/operator).
* ``GET /escalations`` - escalations in one status, newest first.
* ``GET /escalations/{escalation_id}`` - one escalation.
* ``POST /escalations/{escalation_id}/status`` - move it forward (audited).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from backend.application.ports import UnitOfWorkFactory
from backend.application.use_cases.escalations import (
    EscalateFinding,
    GetEscalation,
    ListEscalations,
    MoveEscalation,
)
from backend.domain.escalation import EscalationStatus
from backend.domain.user import User
from backend.interfaces.deps import (
    get_current_user,
    get_uow_factory,
    require_roles,
)
from backend.interfaces.schemas.provisioning import (
    EscalateRequest,
    EscalationListResponse,
    EscalationResponse,
    EscalationStatusRequest,
)

router = APIRouter(tags=["escalations"])

_escalator_required = require_roles("admin", "operator")


@router.post(
    "/findings/{finding_id}/escalate",
    response_model=EscalationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Escalate a finding",
)
async def escalate_finding(
    finding_id: UUID,
    payload: EscalateRequest,
    user: User = Depends(_escalator_required),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
) -> EscalationResponse:
    escalation = await EscalateFinding(uow_factory=uow_factory).execute(
        finding_id=finding_id, actor_id=user.id, reason=payload.reason
    )
    return EscalationResponse.from_domain(escalation)


@router.get(
    "/escalations",
    response_model=EscalationListResponse,
    summary="Escalations in one status, newest first",
)
async def list_escalations(
    _user: User = Depends(get_current_user),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
    status_filter: EscalationStatus = Query(default="open", alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    finding_id: UUID | None = Query(default=None),
) -> EscalationListResponse:
    page = await ListEscalations(uow_factory=uow_factory).execute(
        status=status_filter, limit=limit, offset=offset, finding_id=finding_id
    )
    return EscalationListResponse(
        escalations=[EscalationResponse.from_domain(item) for item in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
        status=page.status,
    )


@router.get(
    "/escalations/{escalation_id}",
    response_model=EscalationResponse,
    summary="One escalation",
)
async def get_escalation(
    escalation_id: UUID,
    _user: User = Depends(get_current_user),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
) -> EscalationResponse:
    escalation = await GetEscalation(uow_factory=uow_factory).execute(escalation_id=escalation_id)
    return EscalationResponse.from_domain(escalation)


@router.post(
    "/escalations/{escalation_id}/status",
    response_model=EscalationResponse,
    summary="Move an escalation forward (admin/operator, audited)",
)
async def move_escalation(
    escalation_id: UUID,
    payload: EscalationStatusRequest,
    user: User = Depends(_escalator_required),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
) -> EscalationResponse:
    escalation = await MoveEscalation(uow_factory=uow_factory).execute(
        escalation_id=escalation_id, to_status=payload.status, actor_id=user.id
    )
    return EscalationResponse.from_domain(escalation)
