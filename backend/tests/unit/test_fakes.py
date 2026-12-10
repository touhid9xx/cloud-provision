"""Behaviour of the in-memory fakes that the use-case tests in later stages rely on."""

from __future__ import annotations

import pytest

from backend.tests.fakes import FakeHealth, FakeUnitOfWork, FakeUnitOfWorkFactory


async def test_fake_unit_counts_a_single_commit(fake_uow: FakeUnitOfWork) -> None:
    async with fake_uow as uow:
        uow.outbox.add({"id": 1})
        await uow.commit()

    assert fake_uow.commit_count == 1
    assert fake_uow.rollback_count == 0
    assert fake_uow.enter_count == 1
    assert fake_uow.outbox.items == [{"id": 1}]


async def _raise_inside(fake_uow: FakeUnitOfWork) -> None:
    async with fake_uow as uow:
        uow.outbox.add({"event_type": "event.ingested"})
        raise ValueError("nope")


async def test_fake_unit_rolls_back_when_the_block_raises(fake_uow: FakeUnitOfWork) -> None:
    with pytest.raises(ValueError, match="nope"):
        await _raise_inside(fake_uow)

    assert fake_uow.commit_count == 0
    assert fake_uow.rollback_count == 1


async def test_no_commit_means_zero_commits(fake_uow: FakeUnitOfWork) -> None:
    async with fake_uow:
        pass

    assert fake_uow.commit_count == 0


async def test_fake_factory_remembers_every_unit_and_sums_commits(
    fake_uow_factory: FakeUnitOfWorkFactory,
) -> None:
    async with fake_uow_factory() as first:
        await first.commit()
    async with fake_uow_factory() as second:
        await second.commit()
        await second.commit()

    assert len(fake_uow_factory.units) == 2
    assert fake_uow_factory.units[0] is not fake_uow_factory.units[1]
    assert fake_uow_factory.commit_count == 3


def test_fake_health_starts_healthy_and_accepts_overrides() -> None:
    health = FakeHealth(kafka="degraded")

    assert health._statuses["db"] == "ok"
    assert health._statuses["kafka"] == "degraded"
