"""Request-ID middleware.

Every request carries an ``X-Request-ID``: a valid incoming value is kept,
anything else is replaced by a generated one. The id is exposed three ways so
a single request can be followed across logs, responses and errors:

* ``request.state.request_id`` and :func:`get_request_id` for handlers,
* the structlog context, so every log line of the request carries it,
* the ``X-Request-ID`` response header.

Each request is also logged as one structured line with its status and latency.
"""

from __future__ import annotations

import re
import time
from contextvars import ContextVar
from typing import Any
from uuid import uuid4

import structlog
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "x-request-id"
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,128}$")

_request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

logger = structlog.stdlib.get_logger()


def get_request_id() -> str | None:
    """The request id of the current task, if the task is handling a request."""
    return _request_id_var.get()


def _resolve_request_id(scope: Scope) -> str:
    headers: list[tuple[bytes, bytes]] = scope.get("headers", [])
    for name, value in headers:
        if name.decode("latin-1").lower() == REQUEST_ID_HEADER:
            candidate = value.decode("latin-1")
            if _REQUEST_ID_PATTERN.fullmatch(candidate):
                return candidate
            break
    return uuid4().hex


class RequestIdMiddleware:
    """Pure ASGI middleware: stamps every HTTP request with a request id."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _resolve_request_id(scope)
        context_token = _request_id_var.set(request_id)
        structlog.contextvars.bind_contextvars(request_id=request_id)
        state: dict[str, Any] = scope.setdefault("state", {})
        state["request_id"] = request_id

        started = time.perf_counter()
        status_code: int | None = None

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                message["headers"] = [
                    *message.get("headers", []),
                    (REQUEST_ID_HEADER.encode("ascii"), request_id.encode("ascii")),
                ]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            logger.info(
                "http_request",
                method=scope.get("method"),
                path=scope.get("path"),
                status=status_code,
                latency_ms=round((time.perf_counter() - started) * 1000, 2),
            )
            structlog.contextvars.unbind_contextvars("request_id")
            _request_id_var.reset(context_token)
