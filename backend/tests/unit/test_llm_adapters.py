"""LLM adapters: fake determinism, disabled refusal, OpenCode wire behaviour."""

from __future__ import annotations

import httpx
import pytest

from backend.domain.exceptions import AdvisoryUnavailableError
from backend.infrastructure.llm.adapters import (
    DisabledLlmAdapter,
    FakeLlmAdapter,
    OpenCodeLlmAdapter,
    build_llm_adapter,
)


async def test_fake_is_deterministic() -> None:
    adapter = FakeLlmAdapter()

    first = await adapter.complete("hello event")
    second = await adapter.complete("hello event")

    assert first == second
    assert adapter.model_name == "fake-advisory-v1"
    assert "Fake advisory" in first


async def test_disabled_always_refuses() -> None:
    with pytest.raises(AdvisoryUnavailableError, match="disabled"):
        await DisabledLlmAdapter().complete("anything")


def ok_handler(request: httpx.Request) -> httpx.Response:
    assert request.headers["Authorization"] == "Bearer test-token"
    body = request.read().decode()
    assert '"model": "test-model"' in body or '"model":"test-model"' in body
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": "Isolate the host and rotate keys."}}]},
    )


async def test_opencode_parses_the_completion() -> None:
    adapter = OpenCodeLlmAdapter(
        base_url="http://llm.test/v1",
        api_token="test-token",
        model="test-model",
        transport=httpx.MockTransport(ok_handler),
    )

    suggestion = await adapter.complete("what next?", system="be brief")

    assert suggestion == "Isolate the host and rotate keys."
    assert adapter.model_name == "test-model"


async def test_opencode_upstream_errors_become_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "boom"})

    adapter = OpenCodeLlmAdapter(
        base_url="http://llm.test/v1",
        api_token="test-token",
        model="test-model",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(AdvisoryUnavailableError, match="HTTP 500"):
        await adapter.complete("anything")


async def test_opencode_without_a_token_refuses_early() -> None:
    adapter = OpenCodeLlmAdapter(base_url="http://llm.test/v1", api_token=None, model="m")

    with pytest.raises(AdvisoryUnavailableError, match="not configured"):
        await adapter.complete("anything")


async def test_opencode_empty_completion_is_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": []})

    adapter = OpenCodeLlmAdapter(
        base_url="http://llm.test/v1",
        api_token="test-token",
        model="test-model",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(AdvisoryUnavailableError, match="no suggestion"):
        await adapter.complete("anything")


async def test_opencode_probe_reports_unreachable_upstream() -> None:
    """The live llm health probe degrades (not raises) when upstream is down."""
    from backend.infrastructure.external.health_probes import DependencyHealth
    from backend.tests.containers import build_sqlite_engine

    engine = build_sqlite_engine()
    try:
        health = DependencyHealth(
            engine=engine,
            redis_broker_url="redis://127.0.0.1:1/0",
            redis_cache_url="redis://127.0.0.1:1/0",
            kafka_bootstrap_servers="127.0.0.1:1",
            floci_endpoint="http://127.0.0.1:1",
            llm_adapter="opencode",
            llm_base_url="http://127.0.0.1:1/v1",
            llm_api_token="test-token",
            llm_model="test-model",
        )

        report = await health.llm()
    finally:
        await engine.dispose()

    assert report.component == "llm"
    assert report.status == "degraded"
    assert report.detail is not None
    assert "opencode" in report.detail


def test_build_selects_by_name() -> None:
    assert isinstance(
        build_llm_adapter(adapter="fake", base_url="x", api_token=None, model="m"),
        FakeLlmAdapter,
    )
    assert isinstance(
        build_llm_adapter(adapter="disabled", base_url="x", api_token=None, model="m"),
        DisabledLlmAdapter,
    )
    assert isinstance(
        build_llm_adapter(adapter="opencode", base_url="x", api_token="t", model="m"),
        OpenCodeLlmAdapter,
    )
