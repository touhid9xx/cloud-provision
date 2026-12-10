"""FastAPI dependencies.

Every dependency reads from ``app.state``, which the composition root has
populated at startup. Nothing is constructed here: this module never imports
infrastructure or composition, only the application ports.
"""

from __future__ import annotations

from typing import cast

from fastapi import Request

from backend.application.ports import ContainerPort, HealthPort, UnitOfWorkFactory
from backend.core.config import Settings


def get_container(request: Request) -> ContainerPort:
    return cast(ContainerPort, request.app.state.container)


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_uow_factory(request: Request) -> UnitOfWorkFactory:
    return get_container(request).uow_factory


def get_health(request: Request) -> HealthPort:
    return get_container(request).health
