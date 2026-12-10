"""Security response headers (B13 hardening).

Pure ASGI middleware registered outermost in the composition root, so every
response - including synthesized error envelopes - carries the headers:

* ``X-Content-Type-Options: nosniff`` - no MIME sniffing of JSON/media.
* ``X-Frame-Options: DENY`` + ``Referrer-Policy: no-referrer`` - the API is
  never framed and never leaks URLs via Referer.
* ``Permissions-Policy`` - camera/microphone/geolocation stay disabled.
* ``Content-Security-Policy: default-src 'none'`` for API/JSON surfaces;
  skipped on ``/docs`` and ``/redoc`` whose UIs load CDN assets.
* ``Cache-Control: no-store`` under ``/api/v1/auth`` - tokens and credential
  responses must never sit in a shared cache.
"""

from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

_BASE_HEADERS: list[tuple[bytes, bytes]] = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=()"),
]
_CSP_HEADER = (
    b"content-security-policy",
    b"default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
)
_NO_STORE_HEADER = (b"cache-control", b"no-store")
_DOCS_PREFIXES = ("/docs", "/redoc")


class SecurityHeadersMiddleware:
    """Adds the hardening headers to every HTTP response that lacks them."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        extra: list[tuple[bytes, bytes]] = []
        if not path.startswith(_DOCS_PREFIXES):
            extra.append(_CSP_HEADER)
        if path.startswith("/api/v1/auth"):
            extra.append(_NO_STORE_HEADER)

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                for name, value in [*_BASE_HEADERS, *extra]:
                    if name not in present:
                        headers.append((name, value))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_wrapper)
