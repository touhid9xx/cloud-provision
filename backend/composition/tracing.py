"""OpenTelemetry wiring for the API process (B10).

Off by default (`OTEL_TRACING_ENABLED=false`): `setup_tracing` returns False
and touches nothing. When enabled it installs one global tracer provider
with an OTLP/HTTP exporter to Jaeger and instruments FastAPI. Called once
from `create_app` in the composition root - the only place tracing is armed.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor

from backend.core.config import Settings

if TYPE_CHECKING:
    from fastapi import FastAPI
    from opentelemetry.sdk.trace.export import SpanExporter


def setup_tracing(
    app: FastAPI,
    settings: Settings,
    *,
    exporter: SpanExporter | None = None,
) -> bool:
    """Arm tracing on ``app`` if enabled (or an exporter is injected for tests)."""
    if not settings.OTEL_TRACING_ENABLED and exporter is None:
        return False
    provider = TracerProvider(resource=Resource({"service.name": settings.OTEL_SERVICE_NAME}))
    provider.add_span_processor(
        SimpleSpanProcessor(
            exporter or OTLPSpanExporter(endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT)
        )
    )
    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app)
    return True
