"""LLM adapters: the advisory completion behind ``LlmAdapterPort``.

Three implementations share one contract: real OpenCode (OpenAI-compatible
chat completions over httpx), a deterministic Fake for tests/local runs, and
Disabled, which always raises ``AdvisoryUnavailableError`` so callers can
degrade gracefully. Selection lives in the composition root
(``build_llm_adapter``); nothing else branches on ``LLM_ADAPTER``.
"""

from __future__ import annotations

from typing import Any

import httpx

from backend.domain.exceptions import AdvisoryUnavailableError


class FakeLlmAdapter:
    """Deterministic stub: same prompt in, same suggestion out."""

    @property
    def model_name(self) -> str:
        return "fake-advisory-v1"

    async def complete(self, prompt: str, *, system: str | None = None) -> str:
        return (
            f"Fake advisory suggestion: reviewed {len(prompt)} characters of event "
            "context; deterministic stub - no action recommended."
        )


class DisabledLlmAdapter:
    """Always unavailable: the pipeline runs deterministically without advice."""

    @property
    def model_name(self) -> str:
        return "disabled"

    async def complete(self, prompt: str, *, system: str | None = None) -> str:
        raise AdvisoryUnavailableError("LLM advisory is disabled (LLM_ADAPTER=disabled).")


class OpenCodeLlmAdapter:
    """OpenAI-compatible chat completions against the OpenCode endpoint."""

    def __init__(
        self,
        *,
        base_url: str,
        api_token: str | None,
        model: str,
        timeout_seconds: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_token = api_token
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    @property
    def model_name(self) -> str:
        return self._model

    async def complete(self, prompt: str, *, system: str | None = None) -> str:
        if not self._api_token:
            raise AdvisoryUnavailableError("OpenCode API token is not configured.")
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        try:
            async with httpx.AsyncClient(
                base_url=self._base_url,
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(
                    "/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_token}"},
                    json={"model": self._model, "temperature": 0.2, "messages": messages},
                )
        except httpx.HTTPError as exc:
            raise AdvisoryUnavailableError(f"LLM request failed ({type(exc).__name__}).") from exc
        if response.status_code != 200:
            raise AdvisoryUnavailableError(f"LLM upstream returned HTTP {response.status_code}.")
        text = _extract_content(response.json())
        if not text:
            raise AdvisoryUnavailableError("LLM response had no suggestion text.")
        return text


def _extract_content(payload: Any) -> str | None:
    """Pull choices[0].message.content out of a chat-completions payload."""
    if not isinstance(payload, dict):
        return None
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        return None
    first = choices[0]
    if not isinstance(first, dict):
        return None
    message = first.get("message")
    if not isinstance(message, dict):
        return None
    content = message.get("content")
    return content.strip() if isinstance(content, str) and content.strip() else None


def build_llm_adapter(
    *,
    adapter: str,
    base_url: str,
    api_token: str | None,
    model: str,
) -> FakeLlmAdapter | DisabledLlmAdapter | OpenCodeLlmAdapter:
    """Select the adapter implementation from settings (composition helper)."""
    if adapter == "fake":
        return FakeLlmAdapter()
    if adapter == "disabled":
        return DisabledLlmAdapter()
    return OpenCodeLlmAdapter(base_url=base_url, api_token=api_token, model=model)
