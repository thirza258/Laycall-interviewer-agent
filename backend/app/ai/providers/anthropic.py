"""Anthropic Messages API provider."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import AsyncIterator

import httpx

from app.ai.providers.base import LLMProvider, ProviderCapabilities, ProviderResult
from app.core.config import get_settings
from app.llm.exceptions import (
    OpenRouterAPIError,
    OpenRouterEmptyResponseError,
    OpenRouterRateLimitError,
    OpenRouterTimeoutError,
)

logger = logging.getLogger(__name__)


class AnthropicProvider(LLMProvider):
    name = "anthropic"
    capabilities = ProviderCapabilities(
        streaming=True, structured_output=False, tool_calling=True, max_context=200000, max_output=8192
    )

    def __init__(self) -> None:
        settings = get_settings()
        self.api_key = settings.ANTHROPIC_API_KEY
        self.base_url = settings.ANTHROPIC_BASE_URL.rstrip("/")
        self.max_retries = max(1, settings.OPENROUTER_MAX_RETRIES)
        self.timeout = settings.OPENROUTER_TIMEOUT
        self._client: httpx.AsyncClient | None = None

    def _client_or_create(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def close(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._client = None

    def _headers(self) -> dict[str, str]:
        return {
            "x-api-key": self.api_key or "",
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

    @staticmethod
    def _split_messages(messages: list[dict[str, str]]) -> tuple[str, list[dict[str, str]]]:
        system_parts: list[str] = []
        converted: list[dict[str, str]] = []
        for message in messages:
            role = message.get("role", "user")
            content = message.get("content", "")
            if role == "system":
                system_parts.append(content)
            else:
                converted.append({"role": "assistant" if role == "assistant" else "user", "content": content})
        if not converted:
            converted = [{"role": "user", "content": "\n\n".join(system_parts) or "Continue."}]
        return "\n\n".join(system_parts), converted

    def _payload(self, messages, model, temperature, max_tokens, stream=False):
        system, converted = self._split_messages(messages)
        payload = {
            "model": model,
            "max_tokens": max_tokens or 4096,
            "temperature": min(max(temperature, 0.0), 1.0),
            "messages": converted,
        }
        if system:
            payload["system"] = system
        if stream:
            payload["stream"] = True
        return payload

    async def generate(self, *, messages, model, temperature=0.7, max_tokens=None, response_format=None):
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                response = await self._client_or_create().post(
                    f"{self.base_url}/v1/messages",
                    headers=self._headers(),
                    json=self._payload(messages, model, temperature, max_tokens),
                )
                result = self._build_result(response, model)
                result.retry_count = attempt - 1
                return result
            except OpenRouterRateLimitError:
                raise
            except (OpenRouterTimeoutError, OpenRouterAPIError) as exc:
                last_error = exc
                status = getattr(exc, "status_code", None)
                retryable = isinstance(exc, OpenRouterTimeoutError) or (
                    isinstance(status, int) and status in {408, 429, 500, 502, 503, 504, 529}
                )
                if not retryable or attempt >= self.max_retries:
                    raise
                await asyncio.sleep(min(2 ** (attempt - 1), 8))
        raise last_error or OpenRouterAPIError("Anthropic request failed", 502)

    def _build_result(self, response: httpx.Response, requested_model: str) -> ProviderResult:
        if response.status_code == 429:
            raise OpenRouterRateLimitError("Rate limit exceeded. Please wait before trying again.")
        if response.status_code >= 400:
            body = response.text[:500]
            logger.error("Anthropic HTTP %s: %s", response.status_code, body)
            raise OpenRouterAPIError("Failed to get response from Anthropic", response.status_code, body)
        body = response.json()
        content_blocks = body.get("content") or []
        content = "".join(
            block.get("text", "") for block in content_blocks if block.get("type") == "text"
        )
        if not content.strip():
            raise OpenRouterEmptyResponseError("Anthropic returned an empty response")
        usage = body.get("usage") or {}
        prompt_tokens = int(usage.get("input_tokens") or 0)
        completion_tokens = int(usage.get("output_tokens") or 0)
        return ProviderResult(
            content=content,
            model=body.get("model") or requested_model,
            finish_reason=body.get("stop_reason") or "stop",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            raw=body,
        )

    async def stream(self, *, messages, model, temperature=0.7, max_tokens=None) -> AsyncIterator[str]:
        client = self._client_or_create()
        try:
            async with client.stream(
                "POST",
                f"{self.base_url}/v1/messages",
                headers=self._headers(),
                json=self._payload(messages, model, temperature, max_tokens, stream=True),
            ) as response:
                if response.status_code >= 400:
                    body = await response.aread()
                    raise OpenRouterAPIError(
                        "Failed to stream from Anthropic", response.status_code, body.decode("utf-8", "replace")[:500]
                    )
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    try:
                        event = json.loads(data)
                    except ValueError:
                        continue
                    if event.get("type") == "content_block_delta":
                        delta = event.get("delta") or {}
                        if delta.get("text"):
                            yield delta["text"]
        except httpx.TimeoutException as exc:
            raise OpenRouterTimeoutError("The LLM request timed out. Please try again.") from exc
        except httpx.HTTPError as exc:
            raise OpenRouterAPIError("Network error occurred", 503, str(exc)) from exc

    async def health_check(self) -> bool:
        try:
            response = await self._client_or_create().get(
                f"{self.base_url}/v1/models", headers=self._headers(), timeout=10.0
            )
            return response.status_code < 500
        except Exception:
            return False