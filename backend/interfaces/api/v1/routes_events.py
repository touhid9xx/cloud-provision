"""Event endpoints.

* ``POST /events`` - ingest one event (admin/operator, rate limited).
  Idempotent: resubmitting the same ``(source, external_id)`` answers 200
  with the event already stored instead of creating a second copy; a fresh
  submission answers 201.
* ``GET /events`` - newest first, paged. Any signed-in account.
* ``GET /events/{event_id}`` - one event. Any signed-in account.
"""

# Deliberately no ``from __future__ import annotations`` in this module: the
# rate limiter wraps ``ingest`` with functools.wraps, and FastAPI then resolves
# string annotations against the *wrapper's* globals (slowapi's module), where
# ``IngestRequest`` does not exist - /openapi.json would fail to build. Real
# annotation objects survive that, so every annotation here is evaluated now.
# (Same constraint as routes_auth.py.)

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from starlette.responses import JSONResponse

from backend.application.ports import LlmAdapterPort, UnitOfWorkFactory
from backend.application.use_cases.advisory import GetAdvisorySuggestion
from backend.application.use_cases.enrichment import EnrichEvent, GetEnrichment
from backend.application.use_cases.events import GetEvent, IngestEvent, ListEvents
from backend.core.config import Settings
from backend.domain.event import Severity
from backend.domain.user import User
from backend.interfaces.deps import (
    get_current_user,
    get_llm_adapter,
    get_settings,
    get_uow_factory,
    require_roles,
)
from backend.interfaces.rate_limit import ADVISORY_LIMIT, INGEST_LIMIT, limiter
from backend.interfaces.schemas.enrichment import (
    AdvisoryResponse,
    EnrichmentResponse,
    EnrichTriggerResponse,
    FindingResponse,
)
from backend.interfaces.schemas.events import (
    EventListResponse,
    EventResponse,
    IngestRequest,
)

router = APIRouter(tags=["events"])

#: Built once so the role check is a variable in the signature rather than a
#: call in a default value.
_ingest_required = require_roles("admin", "operator")


@router.post(
    "/events",
    response_model=EventResponse,
    summary="Ingest one event (idempotent)",
)
@limiter.limit(INGEST_LIMIT)
async def ingest(
    payload: IngestRequest,
    request: Request,
    _user: User = Depends(_ingest_required),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    """``request`` is required by the rate limiter, which reads the caller's address."""
    result = await IngestEvent(uow_factory=uow_factory).execute(
        tenant_id=settings.TENANT_DEFAULT_ID,
        source=payload.source,
        external_id=payload.external_id,
        event_type=payload.event_type,
        severity=payload.severity,
        title=payload.title,
        summary=payload.summary,
        occurred_at=payload.occurred_at,
        payload=payload.payload,
    )
    body = EventResponse.from_domain(result.event).model_dump(mode="json")
    return JSONResponse(
        status_code=status.HTTP_201_CREATED if result.created else status.HTTP_200_OK,
        content=body,
    )


@router.get("/events", response_model=EventListResponse, summary="Received events, newest first")
async def list_events(
    _user: User = Depends(get_current_user),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    severity: Severity | None = Query(default=None),
    source: str | None = Query(default=None, max_length=128),
    q: str | None = Query(default=None, max_length=256),
) -> EventListResponse:
    page = await ListEvents(uow_factory=uow_factory).execute(
        limit=limit, offset=offset, severity=severity, source=source, q=q
    )
    return EventListResponse(
        events=[EventResponse.from_domain(event) for event in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/events/{event_id}", response_model=EventResponse, summary="One received event")
async def get_event(
    event_id: UUID,
    _user: User = Depends(get_current_user),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
) -> EventResponse:
    event = await GetEvent(uow_factory=uow_factory).execute(event_id=event_id)
    return EventResponse.from_domain(event)


@router.get(
    "/events/{event_id}/enrichment",
    response_model=EnrichTriggerResponse,
    summary="The event's enrichment and finding",
)
async def get_event_enrichment(
    event_id: UUID,
    _user: User = Depends(get_current_user),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
) -> EnrichTriggerResponse:
    enrichment, finding = await GetEnrichment(uow_factory=uow_factory).execute(event_id=event_id)
    return EnrichTriggerResponse(
        enrichment=EnrichmentResponse.from_domain(enrichment),
        finding=FindingResponse.from_domain(finding) if finding is not None else None,
        created=False,
    )


@router.post(
    "/events/{event_id}/enrich",
    response_model=EnrichTriggerResponse,
    summary="Enrich one event now (idempotent)",
)
async def enrich_event_now(
    event_id: UUID,
    _user: User = Depends(_ingest_required),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
) -> EnrichTriggerResponse:
    result = await EnrichEvent(uow_factory=uow_factory).execute(event_id=event_id)
    return EnrichTriggerResponse(
        enrichment=EnrichmentResponse.from_domain(result.enrichment),
        finding=FindingResponse.from_domain(result.finding) if result.finding else None,
        created=result.created,
    )


@router.post(
    "/events/{event_id}/advisory",
    response_model=AdvisoryResponse,
    summary="Ask the advisory LLM about this event (rate limited)",
)
@limiter.limit(ADVISORY_LIMIT)
async def event_advisory(
    event_id: UUID,
    request: Request,
    _user: User = Depends(get_current_user),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
    llm: LlmAdapterPort = Depends(get_llm_adapter),
) -> AdvisoryResponse:
    """``request`` is required by the rate limiter, which reads the caller's address."""
    result = await GetAdvisorySuggestion(uow_factory=uow_factory, llm=llm).execute(
        event_id=event_id
    )
    return AdvisoryResponse(
        event_id=result.event_id, model=result.model, suggestion=result.suggestion
    )
