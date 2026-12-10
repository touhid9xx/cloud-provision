"""Shared pytest fixtures.

Unit tests get in-memory fakes only: no network, no database, no sleeps.
Integration tests get a FastAPI app built by the real ``create_app`` with a
test Container (SQLite in-memory, fake health probes).
"""

from __future__ import annotations

import io
import logging
from collections.abc import Iterator
from typing import Any

import pytest
from cryptography.fernet import Fernet

from backend.core.config import Settings
from backend.core.logging import configure_logging
from backend.tests.fakes import FakeUnitOfWork, FakeUnitOfWorkFactory

TEST_JWT_SECRET = "test-only-jwt-secret-0123456789abcdef"


def required_settings() -> dict[str, Any]:
    """The settings that have no default. Everything else keeps its default."""
    return {
        "ENCRYPTION_KEY": Fernet.generate_key().decode("ascii"),
        "JWT_SECRET_KEY": TEST_JWT_SECRET,
        "DATABASE_PASSWORD": "test-database-password",
        "GRAFANA_ADMIN_PASSWORD": "test-grafana-password",
        "LLM_ADAPTER": "fake",
    }


def make_settings(**overrides: Any) -> Settings:
    """Settings for tests. Never reads .env; keyword arguments win over the environment."""
    values: dict[str, Any] = {**required_settings(), **overrides}
    return Settings(_env_file=None, **values)


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def fake_uow() -> FakeUnitOfWork:
    return FakeUnitOfWork()


@pytest.fixture
def fake_uow_factory() -> FakeUnitOfWorkFactory:
    return FakeUnitOfWorkFactory()


@pytest.fixture
def json_logs() -> Iterator[io.StringIO]:
    """Switch logging to the real JSON pipeline, writing into a string buffer."""
    stream = io.StringIO()
    root = logging.getLogger()
    saved_level = root.level
    saved_handlers = list(root.handlers)
    configure_logging("DEBUG", service="accelerator-test", stream=stream)
    try:
        yield stream
    finally:
        for handler in list(root.handlers):
            if handler not in saved_handlers:
                root.removeHandler(handler)
        root.setLevel(saved_level)
