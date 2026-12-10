"""Dependency health probes behind ``/readyz`` and ``/health/*``.

Each probe makes one real round trip to its dependency under a hard timeout,
so a hung dependency can never stall a readiness check. Failure details name
the failure type only: they never include connection strings or credentials.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable

import httpx
from aiokafka import AIOKafkaClient
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from backend.application.ports import ComponentHealth

#: No probe may take longer than this, whatever the underlying client's own timeouts are.
PROBE_TIMEOUT_SECONDS = 2.0

FLOCI_HEALTH_PATH = "/_floci/health"


class ProbeFailure(RuntimeError):
    """A dependency is unreachable, or answered with something unexpected."""


def _elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 2)


class DependencyHealth:
    """HealthPort implementation: one real round trip per dependency."""

    def __init__(
        self,
        *,
        engine: AsyncEngine,
        redis_broker_url: str,
        redis_cache_url: str,
        kafka_bootstrap_servers: str,
        floci_endpoint: str,
        llm_adapter: str,
        llm_base_url: str = "https://opencode.ai/inference/openai/v1",
        llm_api_token: str | None = None,
        llm_model: str = "",
    ) -> None:
        self._engine = engine
        self._redis_broker_url = redis_broker_url
        self._redis_cache_url = redis_cache_url
        self._kafka_bootstrap_servers = kafka_bootstrap_servers
        self._floci_endpoint = floci_endpoint.rstrip("/")
        self._llm_adapter = llm_adapter
        self._llm_base_url = llm_base_url.rstrip("/")
        self._llm_api_token = llm_api_token
        self._llm_model = llm_model

    async def db(self) -> ComponentHealth:
        return await self._guarded("db", self._query_db)

    async def redis(self) -> ComponentHealth:
        async def check() -> None:
            await self._ping_redis("broker", self._redis_broker_url)
            await self._ping_redis("cache", self._redis_cache_url)

        return await self._guarded("redis", check)

    async def kafka(self) -> ComponentHealth:
        return await self._guarded("kafka", self._bootstrap_kafka)

    async def llm(self) -> ComponentHealth:
        if self._llm_adapter == "disabled":
            return ComponentHealth(
                component="llm",
                status="disabled",
                detail="LLM_ADAPTER=disabled: deterministic triage only",
            )
        if self._llm_adapter == "fake":
            return ComponentHealth(
                component="llm",
                status="ok",
                detail="LLM_ADAPTER=fake: deterministic stub, nothing to probe",
            )
        return await self._probe_llm_upstream()

    async def _probe_llm_upstream(self) -> ComponentHealth:
        """Live probe: GET {base}/models; any HTTP answer proves reachability."""
        started = time.perf_counter()
        headers = {"Authorization": f"Bearer {self._llm_api_token}"} if self._llm_api_token else {}
        try:
            async with asyncio.timeout(PROBE_TIMEOUT_SECONDS):
                async with httpx.AsyncClient(timeout=PROBE_TIMEOUT_SECONDS) as client:
                    response = await client.get(f"{self._llm_base_url}/models", headers=headers)
        except TimeoutError:
            return ComponentHealth(
                component="llm",
                status="degraded",
                detail=f"opencode: timed out after {PROBE_TIMEOUT_SECONDS} s",
                latency_ms=_elapsed_ms(started),
            )
        except Exception as exc:
            return ComponentHealth(
                component="llm",
                status="degraded",
                detail=f"opencode: {type(exc).__name__}",
                latency_ms=_elapsed_ms(started),
            )
        if response.status_code == 200:
            return ComponentHealth(
                component="llm",
                status="ok",
                detail=f"opencode: reachable (model {self._llm_model})",
                latency_ms=_elapsed_ms(started),
            )
        return ComponentHealth(
            component="llm",
            status="degraded",
            detail=f"opencode: HTTP {response.status_code}",
            latency_ms=_elapsed_ms(started),
        )

    async def outbox(self) -> ComponentHealth:
        """Pending/dead counts from the outbox table; informational for readiness."""
        started = time.perf_counter()
        try:
            async with asyncio.timeout(PROBE_TIMEOUT_SECONDS):
                async with self._engine.connect() as connection:
                    pending = (
                        await connection.execute(
                            text("SELECT count(*) FROM outbox_messages " "WHERE status = 'pending'")
                        )
                    ).scalar_one()
                    dead = (
                        await connection.execute(
                            text("SELECT count(*) FROM outbox_messages WHERE status = 'dead'")
                        )
                    ).scalar_one()
        except TimeoutError:
            return ComponentHealth(
                component="outbox",
                status="degraded",
                detail=f"timed out after {PROBE_TIMEOUT_SECONDS} s",
                latency_ms=_elapsed_ms(started),
            )
        except Exception as exc:
            return ComponentHealth(
                component="outbox",
                status="degraded",
                detail=f"outbox: {type(exc).__name__}",
                latency_ms=_elapsed_ms(started),
            )
        return ComponentHealth(
            component="outbox",
            status="ok",
            detail=f"{pending} pending, {dead} dead-lettered",
            latency_ms=_elapsed_ms(started),
        )

    async def floci(self) -> ComponentHealth:
        return await self._guarded("floci", self._query_floci)

    async def _guarded(
        self, component: str, check: Callable[[], Awaitable[None]]
    ) -> ComponentHealth:
        started = time.perf_counter()
        try:
            async with asyncio.timeout(PROBE_TIMEOUT_SECONDS):
                await check()
        except TimeoutError:
            return ComponentHealth(
                component=component,
                status="degraded",
                detail=f"timed out after {PROBE_TIMEOUT_SECONDS} s",
                latency_ms=_elapsed_ms(started),
            )
        except Exception as exc:
            detail = str(exc) if isinstance(exc, ProbeFailure) else type(exc).__name__
            return ComponentHealth(
                component=component,
                status="degraded",
                detail=detail,
                latency_ms=_elapsed_ms(started),
            )
        return ComponentHealth(component=component, status="ok", latency_ms=_elapsed_ms(started))

    async def _query_db(self) -> None:
        try:
            async with self._engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except Exception as exc:
            raise ProbeFailure(f"db: {type(exc).__name__}") from exc

    async def _ping_redis(self, role: str, url: str) -> None:
        client = Redis.from_url(
            url,
            socket_connect_timeout=PROBE_TIMEOUT_SECONDS,
            socket_timeout=PROBE_TIMEOUT_SECONDS,
            decode_responses=True,
        )
        try:
            await client.ping()
        except Exception as exc:
            raise ProbeFailure(f"redis {role}: {type(exc).__name__}") from exc
        finally:
            await client.aclose()

    async def _bootstrap_kafka(self) -> None:
        client = AIOKafkaClient(
            bootstrap_servers=self._kafka_bootstrap_servers,
            client_id="accelerator-health",
            request_timeout_ms=int(PROBE_TIMEOUT_SECONDS * 1000),
        )
        try:
            await client.bootstrap()
        except Exception as exc:
            raise ProbeFailure(f"kafka: {type(exc).__name__}") from exc
        finally:
            await client.close()

    async def _query_floci(self) -> None:
        async with httpx.AsyncClient(timeout=PROBE_TIMEOUT_SECONDS) as client:
            response = await client.get(f"{self._floci_endpoint}{FLOCI_HEALTH_PATH}")
        if response.status_code != httpx.codes.OK:
            raise ProbeFailure(f"floci: HTTP {response.status_code}")
        payload = response.json()
        reported = payload.get("status") if isinstance(payload, dict) else None
        if reported != "UP":
            raise ProbeFailure(f"floci: reported status {reported!r}")
