"""Application lifespan: build the container, attach it, dispose it on shutdown."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI

from backend.composition.container import Container, build_container, dispose_container
from backend.core.config import Settings

logger = structlog.stdlib.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    container: Container | None = getattr(app.state, "container", None)
    owns_container = container is None
    if container is None:
        container = build_container(settings)
        app.state.container = container

    logger.info("startup_complete", environment=settings.APP_ENV, version=settings.APP_VERSION)
    try:
        yield
    finally:
        if owns_container:
            await dispose_container(container)
        logger.info("shutdown_complete")
