"""Request body size limit (B13 hardening).

Rejects any request whose declared ``Content-Length`` exceeds the cap with
the standard error envelope (413 ``payload_too_large``) before routing or
body parsing sees it. Requests without a Content-Length (chunked) pass
through - FastAPI/Starlette still handle them, and the cap is a documented
coarse guardrail sized well above legitimate API payloads (event payloads,
configs), not a streaming firewall.
"""

from __future__ import annotations

import json

from starlette.types import ASGIApp, Receive, Scope, Send

from backend.interfaces.middleware.request_id import get_request_id

MAX_BODY_BYTES = 5 * 1024 * 1024


class BodyLimitMiddleware:
    """413 guardrail: oversized declared bodies get the error envelope, early."""

    def __init__(self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self._is_too_large(scope):
            await self.app(scope, receive, send)
            return
        body = json.dumps(
            {
                "error": {
                    "code": "payload_too_large",
                    "message": f"Request body exceeds the {self.max_bytes // (1024 * 1024)} MB limit.",
                    "request_id": get_request_id() or "",
                }
            }
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    def _is_too_large(self, scope: Scope) -> bool:
        for name, value in scope.get("headers", []):
            if name.decode("latin-1").lower() == "content-length":
                try:
                    return int(value.decode("latin-1")) > self.max_bytes
                except ValueError:
                    return False
        return False
