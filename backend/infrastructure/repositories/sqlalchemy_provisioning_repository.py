"""SQLAlchemy repository for provisioning requests.

Bound to the Unit of Work's session: never opens one, never commits.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import cast
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.exceptions import ResourceNotFoundError
from backend.domain.provisioning import (
    REQUEST_STATUSES,
    ProvisioningRequest,
    RequestStatus,
)
from backend.infrastructure.models.provisioning import ProvisioningRequestModel


class SqlAlchemyProvisioningRepository:
    """``ProvisioningRepositoryPort`` over the Unit of Work's session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, request: ProvisioningRequest) -> None:
        self._session.add(_to_model(request))

    async def by_id(self, request_id: UUID) -> ProvisioningRequest | None:
        model = await self._session.get(ProvisioningRequestModel, request_id)
        return _to_domain(model) if model is not None else None

    async def list_by_status(
        self,
        *,
        status: RequestStatus,
        limit: int,
        offset: int,
        q: str | None = None,
    ) -> list[ProvisioningRequest]:
        statement = (
            select(ProvisioningRequestModel)
            .where(ProvisioningRequestModel.status == status)
            .order_by(ProvisioningRequestModel.created_at.desc())
        )
        if q:
            pattern = f"%{q}%"
            statement = statement.where(
                or_(
                    ProvisioningRequestModel.name.ilike(pattern),
                    ProvisioningRequestModel.resource_type.ilike(pattern),
                    ProvisioningRequestModel.region.ilike(pattern),
                )
            )
        result = await self._session.execute(statement.limit(limit).offset(offset))
        return [_to_domain(model) for model in result.scalars().all()]

    async def count_by_status(self, *, status: RequestStatus, q: str | None = None) -> int:
        statement = select(func.count(ProvisioningRequestModel.id)).where(
            ProvisioningRequestModel.status == status
        )
        if q:
            pattern = f"%{q}%"
            statement = statement.where(
                or_(
                    ProvisioningRequestModel.name.ilike(pattern),
                    ProvisioningRequestModel.resource_type.ilike(pattern),
                    ProvisioningRequestModel.region.ilike(pattern),
                )
            )
        result = await self._session.execute(statement)
        return int(result.scalar_one())

    async def update(self, request: ProvisioningRequest) -> None:
        model = await self._session.get(ProvisioningRequestModel, request.id)
        if model is None:
            raise ResourceNotFoundError(f"Provisioning request {request.id} does not exist.")
        model.status = request.status
        model.decided_by = request.decided_by
        model.decided_at = request.decided_at
        model.execution_started_at = request.execution_started_at
        model.execution_finished_at = request.execution_finished_at
        model.execution_output = request.execution_output
        model.failure_reason = request.failure_reason
        await self._session.flush()


def _to_model(request: ProvisioningRequest) -> ProvisioningRequestModel:
    return ProvisioningRequestModel(
        id=request.id,
        requester_id=request.requester_id,
        resource_type=request.resource_type,
        region=request.region,
        name=request.name,
        config=dict(request.config),
        estimated_monthly_cost_cents=request.estimated_monthly_cost_cents,
        status=request.status,
        created_at=request.created_at,
        decided_by=request.decided_by,
        decided_at=request.decided_at,
        execution_started_at=request.execution_started_at,
        execution_finished_at=request.execution_finished_at,
        execution_output=request.execution_output,
        failure_reason=request.failure_reason,
    )


def _to_domain(model: ProvisioningRequestModel) -> ProvisioningRequest:
    if model.status not in REQUEST_STATUSES:
        raise RuntimeError(f"Provisioning row holds {model.status!r}, which is not a status.")
    return ProvisioningRequest(
        id=model.id,
        requester_id=model.requester_id,
        resource_type=model.resource_type,
        region=model.region,
        name=model.name,
        config=dict(model.config or {}),
        estimated_monthly_cost_cents=model.estimated_monthly_cost_cents,
        status=cast(RequestStatus, model.status),
        created_at=_aware(model.created_at),
        decided_by=model.decided_by,
        decided_at=_aware_or_none(model.decided_at),
        execution_started_at=_aware_or_none(model.execution_started_at),
        execution_finished_at=_aware_or_none(model.execution_finished_at),
        execution_output=model.execution_output,
        failure_reason=model.failure_reason,
    )


def _aware(value: datetime) -> datetime:
    """Read a stored timestamp as UTC when the dialect returned it naive (SQLite)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _aware_or_none(value: datetime | None) -> datetime | None:
    return _aware(value) if value is not None else None
