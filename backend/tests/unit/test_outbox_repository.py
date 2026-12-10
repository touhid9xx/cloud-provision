"""The real SqlAlchemyOutboxRepository over in-memory SQLite.

Covers what the fakes cannot: the due-scan predicate (pending + available),
oldest-first ordering, save semantics, and rollback discarding a staged row.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from backend.domain.outbox import OutboxMessage
from backend.infrastructure.unit_of_work.sqlalchemy_unit_of_work import (
    SqlAlchemyUnitOfWorkFactory,
)
from backend.tests.containers import build_sqlite_engine

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


@pytest.fixture
async def factory() -> AsyncIterator[SqlAlchemyUnitOfWorkFactory]:
    engine = build_sqlite_engine()
    yield SqlAlchemyUnitOfWorkFactory(
        async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    )
    await engine.dispose()


def make_message(topic: str, **overrides: object) -> OutboxMessage:
    fields: dict[str, object] = {"topic": topic, "payload": {"n": topic}, "now": NOW}
    fields.update(overrides)
    return OutboxMessage.create(**fields)  # type: ignore[arg-type]


async def test_due_scan_respects_availability_and_order(
    factory: SqlAlchemyUnitOfWorkFactory,
) -> None:
    due_now = make_message("due.now")
    due_later = make_message("due.later", available_at=NOW + timedelta(minutes=1))
    future = make_message("future", available_at=NOW + timedelta(hours=1))
    async with factory() as uow:
        await uow.outbox.add(future)
        await uow.outbox.add(due_now)
        await uow.outbox.add(due_later)
        await uow.commit()

    async with factory() as uow:
        at_now = await uow.outbox.fetch_due(now=NOW, limit=10)
        at_later = await uow.outbox.fetch_due(now=NOW + timedelta(minutes=1), limit=10)

    assert [message.topic for message in at_now] == ["due.now"]
    assert [message.topic for message in at_later] == ["due.now", "due.later"]


async def test_save_persists_the_outcome(factory: SqlAlchemyUnitOfWorkFactory) -> None:
    message = make_message("to.publish")
    async with factory() as uow:
        await uow.outbox.add(message)
        await uow.commit()
    async with factory() as uow:
        await uow.outbox.save(message.mark_published(NOW))
        await uow.commit()

    async with factory() as uow:
        assert await uow.outbox.fetch_due(now=NOW + timedelta(days=1), limit=10) == []


async def _add_then_boom(factory: SqlAlchemyUnitOfWorkFactory) -> None:
    async with factory() as uow:
        await uow.outbox.add(make_message("doomed"))
        raise ValueError("boom")


async def test_an_uncommitted_message_is_rolled_back(
    factory: SqlAlchemyUnitOfWorkFactory,
) -> None:
    with pytest.raises(ValueError, match="boom"):
        await _add_then_boom(factory)

    async with factory() as uow:
        assert await uow.outbox.fetch_due(now=NOW + timedelta(days=1), limit=10) == []
