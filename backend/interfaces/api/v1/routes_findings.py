"""Finding endpoints: potential incidents awaiting triage.

* ``GET /findings`` - findings in one status (default ``open``), paged.
* ``GET /findings/{finding_id}`` - one finding.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query

from backend.application.ports import UnitOfWorkFactory
from backend.application.use_cases.enrichment import GetFinding, ListFindings
from backend.domain.finding import FindingStatus
from backend.domain.user import User
from backend.interfaces.deps import get_current_user, get_uow_factory
from backend.interfaces.schemas.enrichment import FindingListResponse, FindingResponse

router = APIRouter(tags=["findings"])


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


@router.get("/findings/{finding_id}", response_model=FindingResponse, summary="One finding")
async def get_finding(
    finding_id: UUID,
    _user: User = Depends(get_current_user),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
) -> FindingResponse:
    finding = await GetFinding(uow_factory=uow_factory).execute(finding_id=finding_id)
    return FindingResponse.from_domain(finding)
