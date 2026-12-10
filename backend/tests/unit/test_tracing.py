"""setup_tracing: disabled is a no-op; enabled emits spans via the exporter."""

from __future__ import annotations

import httpx
from fastapi import FastAPI
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from backend.composition.tracing import _traces_endpoint, setup_tracing
from backend.tests.conftest import make_settings


def test_traces_endpoint_appends_signal_path_once() -> None:
    assert _traces_endpoint("http://127.0.0.1:4318") == "http://127.0.0.1:4318/v1/traces"
    assert _traces_endpoint("http://127.0.0.1:4318/") == "http://127.0.0.1:4318/v1/traces"
    assert _traces_endpoint("http://127.0.0.1:4318/v1/traces") == "http://127.0.0.1:4318/v1/traces"


def test_disabled_tracing_touches_nothing() -> None:
    app = FastAPI()
    settings = make_settings(OTEL_TRACING_ENABLED=False)

    assert setup_tracing(app, settings) is False


async def test_enabled_tracing_records_request_spans() -> None:
    app = FastAPI()

    @app.get("/ping")
    async def ping() -> dict[str, str]:
        return {"status": "ok"}

    exporter = InMemorySpanExporter()
    settings = make_settings(OTEL_TRACING_ENABLED=True)

    assert setup_tracing(app, settings, exporter=exporter) is True
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/ping")

    assert response.status_code == 200
    spans = exporter.get_finished_spans()
    assert spans
    assert any("/ping" in span.name for span in spans)
