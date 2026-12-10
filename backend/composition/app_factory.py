"""Application factory: the only place where ``FastAPI()`` is constructed."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from backend.composition.container import Container
from backend.composition.lifespan import lifespan
from backend.composition.tracing import setup_tracing
from backend.core.config import Settings
from backend.core.logging import configure_logging
from backend.interfaces.api.v1.routes_audit import router as audit_router
from backend.interfaces.api.v1.routes_auth import router as auth_router
from backend.interfaces.api.v1.routes_escalations import router as escalations_router
from backend.interfaces.api.v1.routes_events import router as events_router
from backend.interfaces.api.v1.routes_findings import router as findings_router
from backend.interfaces.api.v1.routes_health import router as health_router
from backend.interfaces.api.v1.routes_provisioning import router as provisioning_router
from backend.interfaces.errors import register_exception_handlers
from backend.interfaces.middleware.body_limit import BodyLimitMiddleware
from backend.interfaces.middleware.errors import UnhandledExceptionMiddleware
from backend.interfaces.middleware.request_id import RequestIdMiddleware
from backend.interfaces.middleware.security_headers import SecurityHeadersMiddleware
from backend.interfaces.rate_limit import limiter


def create_app(settings: Settings, *, container: Container | None = None) -> FastAPI:
    """Build the application.

    ``container`` is an optional pre-built object graph. Production code leaves
    it out and the lifespan builds one from ``settings``; tests pass their own.
    """
    configure_logging(settings.APP_LOG_LEVEL, service=settings.APP_NAME)

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Secure event-driven observability accelerator with a self-service "
            "infrastructure provisioning portal."
        ),
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.limiter = limiter
    if container is not None:
        app.state.container = container

    # Registration order is inside-out: BodyLimit sits inside RequestId (so
    # its 413 envelope carries the request id), SecurityHeaders outermost
    # (so even synthesized error responses carry the hardening headers).
    app.add_middleware(BodyLimitMiddleware)
    app.add_middleware(UnhandledExceptionMiddleware)
    app.add_middleware(RequestIdMiddleware)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["x-request-id"],
        )
    app.add_middleware(SecurityHeadersMiddleware)
    register_exception_handlers(app)

    # Health routes answer at the root (probes, operators) and under the API
    # prefix (API clients). Authentication is an API concern and lives only
    # under the prefix.
    app.include_router(health_router)
    app.include_router(health_router, prefix=settings.API_PREFIX)
    app.include_router(auth_router, prefix=settings.API_PREFIX)
    app.include_router(events_router, prefix=settings.API_PREFIX)
    app.include_router(findings_router, prefix=settings.API_PREFIX)
    app.include_router(audit_router, prefix=settings.API_PREFIX)
    app.include_router(escalations_router, prefix=settings.API_PREFIX)
    app.include_router(provisioning_router, prefix=settings.API_PREFIX)

    Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
    setup_tracing(app, settings)
    return app
