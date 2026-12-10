"""Audit endpoints: the accountability trail (admin only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from backend.application.ports import UnitOfWorkFactory
from backend.application.use_cases.triage import ListAudit
from backend.domain.user import User
from backend.interfaces.deps import get_uow_factory, require_roles
from backend.interfaces.schemas.enrichment import AuditEntryResponse, AuditListResponse

router = APIRouter(tags=["audit"])

_admin_required = require_roles("admin")


@router.get("/audit", response_model=AuditListResponse, summary="Audit entries, newest first")
async def list_audit(
    _admin: User = Depends(_admin_required),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> AuditListResponse:
    page = await ListAudit(uow_factory=uow_factory).execute(limit=limit, offset=offset)
    return AuditListResponse(
        entries=[AuditEntryResponse.from_domain(entry) for entry in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )
