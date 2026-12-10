"""GetAdvisorySuggestion over fakes: context assembly and failure paths."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from backend.application.ports import UnitOfWorkFactory
from backend.application.use_cases.advisory import GetAdvisorySuggestion
from backend.application.use_cases.enrichment import EnrichEvent
from backend.application.use_cases.events import IngestEvent
from backend.domain.exceptions import AdvisoryUnavailableError, ResourceNotFoundError
from backend.infrastructure.llm.adapters import DisabledLlmAdapter, FakeLlmAdapter
from backend.tests.fakes import FakeUnitOfWorkFactory

TENANT = UUID("00000000-0000-0000-0000-000000000001")


def _factory(uow: FakeUnitOfWorkFactory) -> UnitOfWorkFactory:
    return cast(UnitOfWorkFactory, uow)


@pytest.fixture
def uow() -> FakeUnitOfWorkFactory:
    return FakeUnitOfWorkFactory()


async def ingest(uow: FakeUnitOfWorkFactory, **overrides: Any) -> Any:
    fields: dict[str, Any] = {
        "tenant_id": TENANT,
        "source": "guardduty",
        "external_id": "evt-adv-1",
        "event_type": "unauthorized_api_call",
        "severity": "high",
        "title": "Console login without MFA",
        "occurred_at": datetime.now(UTC) - timedelta(minutes=5),
        "payload": {"mfa_present": False, "failed_attempts": 7},
    }
    fields.update(overrides)
    return await IngestEvent(uow_factory=_factory(uow)).execute(**fields)


async def test_suggestion_uses_the_stored_enrichment(uow: FakeUnitOfWorkFactory) -> None:
    stored = await ingest(uow)
    await EnrichEvent(uow_factory=_factory(uow)).execute(event_id=stored.event.id)

    result = await GetAdvisorySuggestion(uow_factory=_factory(uow), llm=FakeLlmAdapter()).execute(
        event_id=stored.event.id
    )

    assert result.event_id == stored.event.id
    assert result.model == "fake-advisory-v1"
    assert "Fake advisory" in result.suggestion


async def test_unenriched_event_has_no_advisory(uow: FakeUnitOfWorkFactory) -> None:
    stored = await ingest(uow)

    with pytest.raises(ResourceNotFoundError):
        await GetAdvisorySuggestion(uow_factory=_factory(uow), llm=FakeLlmAdapter()).execute(
            event_id=stored.event.id
        )


async def test_missing_event_is_not_found(uow: FakeUnitOfWorkFactory) -> None:
    with pytest.raises(ResourceNotFoundError):
        await GetAdvisorySuggestion(uow_factory=_factory(uow), llm=FakeLlmAdapter()).execute(
            event_id=uuid4()
        )


async def test_disabled_adapter_propagates_unavailable(uow: FakeUnitOfWorkFactory) -> None:
    stored = await ingest(uow)
    await EnrichEvent(uow_factory=_factory(uow)).execute(event_id=stored.event.id)

    with pytest.raises(AdvisoryUnavailableError):
        await GetAdvisorySuggestion(uow_factory=_factory(uow), llm=DisabledLlmAdapter()).execute(
            event_id=stored.event.id
        )
