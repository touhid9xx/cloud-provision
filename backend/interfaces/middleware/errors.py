"""Catch-all middleware for exceptions no handler claims.

Starlette runs the handler registered for ``Exception`` in
``ServerErrorMiddleware``, which sits *outside* every user middleware. A
response produced there never passes through ``RequestIdMiddleware``, so it
would carry no ``X-Request-ID`` header. This middleware sits inside it: an
unhandled exception is logged with its traceback and answered with the same
error envelope as every other failure, while the response still travels
through the request-id and access-log layers.
"""

from __future__ import annotations

import structlog
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.interfaces.errors import internal_error_response

logger = structlog.stdlib.get_logger()


class UnhandledExceptionMiddleware:
    """Turn any uncaught exception into the standard 500 error envelope."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            if response_started:
                raise
            logger.exception("unhandled_exception", path=scope.get("path"))
            response = internal_error_response(Request(scope))
            await response(scope, receive, send)
