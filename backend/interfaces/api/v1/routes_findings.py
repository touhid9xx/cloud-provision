"""Finding endpoints: potential incidents awaiting triage.

* ``GET /findings`` - findings in one status (default ``open``), paged.
* ``GET /findings/{finding_id}`` - one finding.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query

from backend.application.ports import UnitOfWorkFactory
from backend.application.use_cases.enrichment import GetFinding, ListFindings
from backend.application.use_cases.triage import TriageFinding
from backend.domain.finding import FindingStatus
from backend.domain.user import User
from backend.interfaces.deps import get_current_user, get_uow_factory, require_roles
from backend.interfaces.schemas.enrichment import (
    FindingListResponse,
    FindingResponse,
    TriageRequest,
)

router = APIRouter(tags=["findings"])

#: Built once so the role check is a variable in the signature rather than a
#: call in a default value.
_triager_required = require_roles("admin", "operator")


@router.get("/findings", response_model=FindingListResponse, summary="Findings, newest first")
async def list_findings(
    _user: User = Depends(get_current_user),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
    status_filter: FindingStatus = Query(default="open", alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    q: str | None = Query(default=None, max_length=256),
) -> FindingListResponse:
    page = await ListFindings(uow_factory=uow_factory).execute(
        status=status_filter, limit=limit, offset=offset, q=q
    )
    return FindingListResponse(
        findings=[FindingResponse.from_domain(finding) for finding in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
        status=page.status,
    )


@router.post(
    "/findings/{finding_id}/triage",
    response_model=FindingResponse,
    summary="Move a finding to a new status (audited)",
)
async def triage_finding(
    finding_id: UUID,
    payload: TriageRequest,
    user: User = Depends(_triager_required),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
) -> FindingResponse:
    finding = await TriageFinding(uow_factory=uow_factory).execute(
        finding_id=finding_id, to_status=payload.status, actor_id=user.id
    )
    return FindingResponse.from_domain(finding)


@router.get("/findings/{finding_id}", response_model=FindingResponse, summary="One finding")
async def get_finding(
    finding_id: UUID,
    _user: User = Depends(get_current_user),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
) -> FindingResponse:
    finding = await GetFinding(uow_factory=uow_factory).execute(finding_id=finding_id)
    return FindingResponse.from_domain(finding)
