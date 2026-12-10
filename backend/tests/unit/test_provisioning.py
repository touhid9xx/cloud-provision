"""Provisioning intake + escalation rules and use cases over fakes."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from backend.application.ports import UnitOfWorkFactory
from backend.application.use_cases.enrichment import EnrichEvent
from backend.application.use_cases.escalations import EscalateFinding, MoveEscalation
from backend.application.use_cases.events import IngestEvent
from backend.application.use_cases.provisioning import (
    CreateProvisioningRequest,
    DecideProvisioningRequest,
    ExecuteProvisioningRequest,
)
from backend.domain.escalation import Escalation
from backend.domain.exceptions import (
    CostCapExceededError,
    ResourceNotFoundError,
    TerraformExecutionError,
    UnsupportedResourceTypeError,
    ValidationError,
)
from backend.domain.provisioning import ProvisioningRequest
from backend.tests.fakes import FakeUnitOfWorkFactory

TENANT = UUID("00000000-0000-0000-0000-000000000001")
ACTOR = uuid4()
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def _factory(uow: FakeUnitOfWorkFactory) -> UnitOfWorkFactory:
    return cast(UnitOfWorkFactory, uow)


@pytest.fixture
def uow() -> FakeUnitOfWorkFactory:
    return FakeUnitOfWorkFactory()


def make_create(uow: FakeUnitOfWorkFactory) -> CreateProvisioningRequest:
    return CreateProvisioningRequest(
        uow_factory=_factory(uow),
        approved_modules={"vpc", "s3"},
        monthly_cost_cap_dollars=500.0,
    )


def request_kwargs(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "requester_id": ACTOR,
        "resource_type": "vpc",
        "region": "us-east-1",
        "name": "team-sandbox-vpc",
        "config": {"cidr": "10.0.0.0/16"},
        "estimated_monthly_cost_dollars": 120.50,
    }
    fields.update(overrides)
    return fields


# --------------------------------------------------------------------------------------
# Domain validation
# --------------------------------------------------------------------------------------
def test_create_rejects_bad_region_name_and_cents() -> None:
    base = request_kwargs(estimated_monthly_cost_cents=1)
    base.pop("estimated_monthly_cost_dollars")
    with pytest.raises(ValidationError):
        ProvisioningRequest.create(**{**base, "region": "nowhere"})
    with pytest.raises(ValidationError):
        ProvisioningRequest.create(**{**base, "name": "Bad_Name"})
    with pytest.raises(ValidationError):
        ProvisioningRequest.create(**{**base, "estimated_monthly_cost_cents": -5})


def test_escalation_transitions_are_forward_only() -> None:
    escalation = Escalation.create(
        finding_id=uuid4(), event_id=uuid4(), reason="needs eyes", severity="high", now=NOW
    )

    closed = escalation.with_status("closed", now=NOW)
    assert closed.resolved_at == NOW
    with pytest.raises(ValidationError):
        closed.with_status("open")


# --------------------------------------------------------------------------------------
# Intake policy
# --------------------------------------------------------------------------------------
async def test_create_stores_pending_request_with_audit(uow: FakeUnitOfWorkFactory) -> None:
    created = await make_create(uow).execute(**request_kwargs())

    assert created.status == "pending_approval"
    assert created.estimated_monthly_cost_cents == 12050
    assert uow.commit_count == 1
    assert len(uow.repos.audit.items) == 1
    assert uow.repos.audit.items[0].action == "provisioning.requested"


async def test_unapproved_type_is_refused_before_any_write(uow: FakeUnitOfWorkFactory) -> None:
    with pytest.raises(UnsupportedResourceTypeError):
        await make_create(uow).execute(**request_kwargs(resource_type="lambda"))

    assert uow.units == []


async def test_over_cap_is_refused_before_any_write(uow: FakeUnitOfWorkFactory) -> None:
    with pytest.raises(CostCapExceededError) as exc_info:
        await make_create(uow).execute(**request_kwargs(estimated_monthly_cost_dollars=9999.0))

    assert exc_info.value.details["estimated_monthly_cost_dollars"] == 9999.0
    assert exc_info.value.details["monthly_cost_cap_dollars"] == 500.0
    assert uow.units == []


# --------------------------------------------------------------------------------------
# Decisions
# --------------------------------------------------------------------------------------
async def test_approve_records_decider_and_audit(uow: FakeUnitOfWorkFactory) -> None:
    created = await make_create(uow).execute(**request_kwargs())
    decider = uuid4()

    decided = await DecideProvisioningRequest(uow_factory=_factory(uow)).execute(
        request_id=created.id, decision="approved", actor_id=decider
    )

    assert decided.status == "approved"
    assert decided.decided_by == decider
    assert decided.decided_at is not None
    assert uow.repos.audit.items[-1].action == "provisioning.approved"


async def test_same_decision_is_a_no_op_and_opposite_is_refused(
    uow: FakeUnitOfWorkFactory,
) -> None:
    created = await make_create(uow).execute(**request_kwargs())
    decide = DecideProvisioningRequest(uow_factory=_factory(uow))
    await decide.execute(request_id=created.id, decision="approved", actor_id=ACTOR)
    commits_before = uow.commit_count

    again = await decide.execute(request_id=created.id, decision="approved", actor_id=ACTOR)
    assert again.status == "approved"
    assert uow.commit_count == commits_before

    with pytest.raises(ValidationError):
        await decide.execute(request_id=created.id, decision="rejected", actor_id=ACTOR)


async def test_deciding_a_missing_request_is_not_found(uow: FakeUnitOfWorkFactory) -> None:
    with pytest.raises(ResourceNotFoundError):
        await DecideProvisioningRequest(uow_factory=_factory(uow)).execute(
            request_id=uuid4(), decision="approved", actor_id=ACTOR
        )


# --------------------------------------------------------------------------------------
# Escalations
# --------------------------------------------------------------------------------------
async def enriched_finding(uow: FakeUnitOfWorkFactory) -> tuple[UUID, UUID]:
    fields: dict[str, Any] = {
        "tenant_id": TENANT,
        "source": "guardduty",
        "external_id": "evt-b7-1",
        "event_type": "unauthorized_api_call",
        "severity": "high",
        "title": "Console login without MFA",
        "occurred_at": datetime.now(UTC) - timedelta(minutes=5),
        "payload": {"mfa_present": False, "failed_attempts": 7},
    }
    ingested = await IngestEvent(uow_factory=_factory(uow)).execute(**fields)
    enriched = await EnrichEvent(uow_factory=_factory(uow)).execute(event_id=ingested.event.id)
    assert enriched.finding is not None
    return ingested.event.id, enriched.finding.id


async def test_escalate_and_close_round_trip(uow: FakeUnitOfWorkFactory) -> None:
    _, finding_id = await enriched_finding(uow)

    escalation = await EscalateFinding(uow_factory=_factory(uow)).execute(
        finding_id=finding_id, actor_id=ACTOR, reason="Needs IR lead review"
    )
    assert escalation.status == "open"
    assert escalation.severity == "critical"  # mirrors the finding's derived severity
    assert uow.repos.audit.items[-1].action == "finding.escalated"

    closed = await MoveEscalation(uow_factory=_factory(uow)).execute(
        escalation_id=escalation.id, to_status="closed", actor_id=ACTOR
    )
    assert closed.status == "closed"
    assert closed.resolved_at is not None
    assert uow.repos.audit.items[-1].action == "escalation.closed"


async def test_request_search_and_finding_scoped_escalations(
    uow: FakeUnitOfWorkFactory,
) -> None:
    from backend.application.use_cases.escalations import ListEscalations
    from backend.application.use_cases.provisioning import ListProvisioningRequests

    await make_create(uow).execute(**request_kwargs())
    await make_create(uow).execute(
        **request_kwargs(name="data-lake-s3", resource_type="s3", region="eu-west-2")
    )

    by_name = await ListProvisioningRequests(uow_factory=_factory(uow)).execute(q="sandbox")
    by_region = await ListProvisioningRequests(uow_factory=_factory(uow)).execute(q="EU-WEST")
    everything = await ListProvisioningRequests(uow_factory=_factory(uow)).execute(q="  ")

    assert by_name.total == 1
    assert by_name.items[0].name == "team-sandbox-vpc"
    assert by_region.total == 1
    assert by_region.items[0].name == "data-lake-s3"
    assert everything.total == 2

    _, finding_id = await enriched_finding(uow)
    await EscalateFinding(uow_factory=_factory(uow)).execute(
        finding_id=finding_id, actor_id=ACTOR, reason="needs eyes"
    )
    scoped = await ListEscalations(uow_factory=_factory(uow)).execute(finding_id=finding_id)
    unscoped = await ListEscalations(uow_factory=_factory(uow)).execute(finding_id=uuid4())

    assert scoped.total == 1
    assert unscoped.total == 0


class FakeExecutor:
    """TerraformExecutorPort double: records calls, optionally fails."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.fail = False

    async def plan(self, request: ProvisioningRequest) -> str:
        self.calls.append("plan")
        return "plan ok"

    async def apply(self, request: ProvisioningRequest) -> str:
        self.calls.append("apply")
        if self.fail:
            raise TerraformExecutionError("boom-fake")
        return "apply ok"


async def approved_request(uow: FakeUnitOfWorkFactory) -> ProvisioningRequest:
    created = await make_create(uow).execute(**request_kwargs())
    return await DecideProvisioningRequest(uow_factory=_factory(uow)).execute(
        request_id=created.id, decision="approved", actor_id=ACTOR
    )


async def test_execution_success_records_output_and_audit(uow: FakeUnitOfWorkFactory) -> None:
    approved = await approved_request(uow)
    executor = FakeExecutor()

    finished = await ExecuteProvisioningRequest(
        uow_factory=_factory(uow), executor=executor
    ).execute(request_id=approved.id, actor_id=ACTOR)

    assert finished.status == "executed"
    assert finished.execution_output == "apply ok"
    assert finished.execution_started_at is not None
    assert finished.execution_finished_at is not None
    assert executor.calls == ["plan", "apply"]
    actions = [entry.action for entry in uow.repos.audit.items]
    assert "provisioning.executing" in actions
    assert "provisioning.executed" in actions


async def test_execution_failure_is_recorded_not_raised(uow: FakeUnitOfWorkFactory) -> None:
    approved = await approved_request(uow)
    executor = FakeExecutor()
    executor.fail = True

    finished = await ExecuteProvisioningRequest(
        uow_factory=_factory(uow), executor=executor
    ).execute(request_id=approved.id, actor_id=ACTOR)

    assert finished.status == "failed"
    assert finished.failure_reason is not None
    assert "boom-fake" in finished.failure_reason
    assert uow.repos.audit.items[-1].action == "provisioning.failed"


async def test_executing_a_pending_request_is_refused(uow: FakeUnitOfWorkFactory) -> None:
    created = await make_create(uow).execute(**request_kwargs())

    with pytest.raises(ValidationError):
        await ExecuteProvisioningRequest(
            uow_factory=_factory(uow), executor=FakeExecutor()
        ).execute(request_id=created.id, actor_id=ACTOR)


async def test_finished_requests_are_not_executed_twice(uow: FakeUnitOfWorkFactory) -> None:
    approved = await approved_request(uow)
    executor = FakeExecutor()
    run = ExecuteProvisioningRequest(uow_factory=_factory(uow), executor=executor)
    await run.execute(request_id=approved.id, actor_id=ACTOR)
    calls_before = list(executor.calls)

    again = await run.execute(request_id=approved.id, actor_id=ACTOR)

    assert again.status == "executed"
    assert executor.calls == calls_before


async def test_escalating_a_missing_finding_is_not_found(uow: FakeUnitOfWorkFactory) -> None:
    with pytest.raises(ResourceNotFoundError):
        await EscalateFinding(uow_factory=_factory(uow)).execute(
            finding_id=uuid4(), actor_id=ACTOR, reason="nobody home"
        )
