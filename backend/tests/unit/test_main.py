"""The uvicorn entrypoint module."""

from __future__ import annotations

import importlib

import pytest
from fastapi import FastAPI

from backend.tests.conftest import required_settings


def test_main_module_builds_the_app_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in required_settings().items():
        monkeypatch.setenv(name, value)

    module = importlib.import_module("backend.main")

    assert isinstance(module.app, FastAPI)
    assert module.app.state.settings.APP_NAME == "observability-accelerator"
