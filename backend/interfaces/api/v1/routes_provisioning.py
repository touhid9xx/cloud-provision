"""Provisioning intake endpoints.

* ``POST /provisioning/requests`` - submit a request (any signed-in account;
  allowlist + cost-cap policy enforced in the use case). 201.
* ``GET /provisioning/requests`` - requests in one status, newest first.
* ``GET /provisioning/requests/{request_id}`` - one request.
* ``POST /provisioning/requests/{request_id}/decide`` - approve/reject
  (admin only, audited).
* ``POST /provisioning/requests/{request_id}/execute`` - run Terraform for
  an approved request (admin only, rate limited, audited outcome).
"""

# Deliberately no ``from __future__ import annotations`` in this module: the
# rate limiter wraps ``execute_request`` with functools.wraps, and FastAPI
# then resolves string annotations against the *wrapper's* globals (slowapi's
# module) - see routes_auth.py for the full explanation.

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status

from backend.application.ports import TerraformExecutorPort, UnitOfWorkFactory
from backend.application.use_cases.provisioning import (
    CreateProvisioningRequest,
    DecideProvisioningRequest,
    ExecuteProvisioningRequest,
    GetProvisioningRequest,
    ListProvisioningRequests,
)
from backend.core.config import Settings
from backend.domain.provisioning import ProvisioningRequest, RequestStatus
from backend.domain.user import User
from backend.interfaces.deps import (
    get_current_user,
    get_settings,
    get_terraform_executor,
    get_uow_factory,
    require_roles,
)
from backend.interfaces.rate_limit import PROVISIONING_LIMIT, limiter
from backend.interfaces.schemas.provisioning import (
    CreateProvisioningRequestRequest,
    DecideRequest,
    ProvisioningListResponse,
    ProvisioningRequestResponse,
)

router = APIRouter(tags=["provisioning"])

_decider_required = require_roles("admin")


@router.post(
    "/provisioning/requests",
    response_model=ProvisioningRequestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a provisioning request",
)
async def create_request(
    payload: CreateProvisioningRequestRequest,
    user: User = Depends(get_current_user),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
    settings: Settings = Depends(get_settings),
) -> ProvisioningRequestResponse:
    created = await CreateProvisioningRequest(
        uow_factory=uow_factory,
        approved_modules=settings.approved_modules,
        monthly_cost_cap_dollars=settings.PROVISIONING_MONTHLY_COST_CAP,
    ).execute(
        requester_id=user.id,
        resource_type=payload.resource_type,
        region=payload.region,
        name=payload.name,
        config=payload.config,
        estimated_monthly_cost_dollars=payload.estimated_monthly_cost_dollars,
    )
    return ProvisioningRequestResponse.from_domain(created)


@router.get(
    "/provisioning/requests",
    response_model=ProvisioningListResponse,
    summary="Requests in one status, newest first",
)
async def list_requests(
    _user: User = Depends(get_current_user),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
    status_filter: RequestStatus = Query(default="pending_approval", alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    q: str | None = Query(default=None, max_length=256),
) -> ProvisioningListResponse:
    page = await ListProvisioningRequests(uow_factory=uow_factory).execute(
        status=status_filter, limit=limit, offset=offset, q=q
    )
    return ProvisioningListResponse(
        requests=[ProvisioningRequestResponse.from_domain(item) for item in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
        status=page.status,
    )


@router.get(
    "/provisioning/requests/{request_id}",
    response_model=ProvisioningRequestResponse,
    summary="One provisioning request",
)
async def get_request(
    request_id: UUID,
    _user: User = Depends(get_current_user),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
) -> ProvisioningRequestResponse:
    request = await GetProvisioningRequest(uow_factory=uow_factory).execute(request_id=request_id)
    return ProvisioningRequestResponse.from_domain(request)


@router.post(
    "/provisioning/requests/{request_id}/decide",
    response_model=ProvisioningRequestResponse,
    summary="Approve or reject a request (admin, audited)",
)
async def decide_request(
    request_id: UUID,
    payload: DecideRequest,
    user: User = Depends(_decider_required),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
) -> ProvisioningRequestResponse:
    decided: ProvisioningRequest = await DecideProvisioningRequest(uow_factory=uow_factory).execute(
        request_id=request_id, decision=payload.decision, actor_id=user.id
    )
    return ProvisioningRequestResponse.from_domain(decided)


@router.post(
    "/provisioning/requests/{request_id}/execute",
    response_model=ProvisioningRequestResponse,
    summary="Execute an approved request via Terraform (admin, audited)",
)
@limiter.limit(PROVISIONING_LIMIT)
async def execute_request(
    request_id: UUID,
    request: Request,
    user: User = Depends(_decider_required),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
    executor: TerraformExecutorPort = Depends(get_terraform_executor),
) -> ProvisioningRequestResponse:
    """``request`` is required by the rate limiter, which reads the caller's address."""
    executed = await ExecuteProvisioningRequest(uow_factory=uow_factory, executor=executor).execute(
        request_id=request_id, actor_id=user.id
    )
    return ProvisioningRequestResponse.from_domain(executed)
