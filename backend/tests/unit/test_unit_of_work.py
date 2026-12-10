"""The real Unit of Work over an in-memory SQLite database."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.infrastructure.unit_of_work.sqlalchemy_unit_of_work import (
    SqlAlchemyUnitOfWork,
    SqlAlchemyUnitOfWorkFactory,
)
from backend.tests.containers import build_sqlite_engine

REPOSITORY_ATTRIBUTES = (
    "events",
    "findings",
    "enrichments",
    "triage",
    "escalations",
    "audit",
    "users",
    "outbox",
    "provisioning",
)


@pytest.fixture
async def session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = build_sqlite_engine()
    async with engine.begin() as connection:
        await connection.execute(
            text("CREATE TABLE probe (id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
        )
    yield async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    await engine.dispose()


async def _insert(uow: SqlAlchemyUnitOfWork, value: str) -> None:
    await uow.session.execute(text("INSERT INTO probe (value) VALUES (:value)"), {"value": value})


async def _row_count(session_factory: async_sessionmaker[AsyncSession]) -> int:
    async with session_factory() as session:
        return int((await session.execute(text("SELECT count(*) FROM probe"))).scalar_one())


async def test_commit_persists_the_transaction(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with SqlAlchemyUnitOfWork(session_factory) as uow:
        await _insert(uow, "committed")
        await uow.commit()

    assert await _row_count(session_factory) == 1


async def test_rollback_discards_the_transaction(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with SqlAlchemyUnitOfWork(session_factory) as uow:
        await _insert(uow, "rolled back")
        await uow.rollback()
        await uow.commit()

    assert await _row_count(session_factory) == 0


async def _raise_inside(session_factory: async_sessionmaker[AsyncSession]) -> None:
    async with SqlAlchemyUnitOfWork(session_factory) as uow:
        await _insert(uow, "doomed")
        raise RuntimeError("boom")


async def test_exception_inside_the_block_rolls_back(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    with pytest.raises(RuntimeError, match="boom"):
        await _raise_inside(session_factory)

    assert await _row_count(session_factory) == 0


async def test_leaving_the_block_without_commit_discards_writes(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with SqlAlchemyUnitOfWork(session_factory) as uow:
        await _insert(uow, "forgotten")

    assert await _row_count(session_factory) == 0


async def test_session_is_unavailable_outside_the_block(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    uow = SqlAlchemyUnitOfWork(session_factory)

    with pytest.raises(RuntimeError, match="not open"):
        _ = uow.session


async def test_repositories_are_bound_to_the_unit_of_work_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with SqlAlchemyUnitOfWork(session_factory) as uow:
        for attribute in REPOSITORY_ATTRIBUTES:
            repository = getattr(uow, attribute)
            assert repository._session is uow.session


async def test_every_repository_is_bound(session_factory: async_sessionmaker[AsyncSession]) -> None:
    async with SqlAlchemyUnitOfWork(session_factory) as uow:
        bound = [attribute for attribute in REPOSITORY_ATTRIBUTES if hasattr(uow, attribute)]

    assert bound == list(REPOSITORY_ATTRIBUTES)


async def test_the_unit_can_be_reused_after_it_closes(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    uow = SqlAlchemyUnitOfWork(session_factory)
    async with uow:
        await _insert(uow, "first")
        await uow.commit()

    async with uow:
        await _insert(uow, "second")
        await uow.commit()

    assert await _row_count(session_factory) == 2


async def test_entering_twice_is_rejected(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    uow = SqlAlchemyUnitOfWork(session_factory)
    async with uow:
        with pytest.raises(RuntimeError, match="already open"):
            await uow.__aenter__()


def test_factory_creates_a_fresh_unit_per_call(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    factory = SqlAlchemyUnitOfWorkFactory(session_factory)

    first, second = factory(), factory()

    assert isinstance(first, SqlAlchemyUnitOfWork)
    assert second is not first
