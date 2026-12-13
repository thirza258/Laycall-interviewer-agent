"""Google Gemini generateContent provider."""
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


class GeminiProvider(LLMProvider):
    name = "gemini"
    capabilities = ProviderCapabilities(
        streaming=True, structured_output=True, tool_calling=True, max_context=1000000, max_output=8192
    )

    def __init__(self) -> None:
        settings = get_settings()
        self.api_key = settings.GEMINI_API_KEY
        self.base_url = settings.GEMINI_BASE_URL.rstrip("/")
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

    def _payload(self, messages, temperature, max_tokens, response_format):
        system_parts: list[str] = []
        contents: list[dict] = []
        for message in messages:
            role = message.get("role", "user")
            content = message.get("content", "")
            if role == "system":
                system_parts.append(content)
                continue
            contents.append({
                "role": "model" if role == "assistant" else "user",
                "parts": [{"text": content}],
            })
        if not contents:
            contents = [{"role": "user", "parts": [{"text": "\n\n".join(system_parts) or "Continue."}]}]
        payload: dict = {
            "contents": contents,
            "generationConfig": {"temperature": temperature},
        }
        if max_tokens:
            payload["generationConfig"]["maxOutputTokens"] = max_tokens
        if response_format and response_format.get("type") == "json_object":
            payload["generationConfig"]["responseMimeType"] = "application/json"
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        return payload

    async def generate(self, *, messages, model, temperature=0.7, max_tokens=None, response_format=None):
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                response = await self._client_or_create().post(
                    f"{self.base_url}/models/{model}:generateContent",
                    params={"key": self.api_key or ""},
                    json=self._payload(messages, temperature, max_tokens, response_format),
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
                    isinstance(status, int) and status in {408, 429, 500, 502, 503, 504}
                )
                if not retryable or attempt >= self.max_retries:
                    raise
                await asyncio.sleep(min(2 ** (attempt - 1), 8))
        raise last_error or OpenRouterAPIError("Gemini request failed", 502)

    def _build_result(self, response: httpx.Response, requested_model: str) -> ProviderResult:
        if response.status_code == 429:
            raise OpenRouterRateLimitError("Rate limit exceeded. Please wait before trying again.")
        if response.status_code >= 400:
            detail = response.text[:500]
            logger.error("Gemini HTTP %s: %s", response.status_code, detail)
            raise OpenRouterAPIError("Failed to get response from Gemini", response.status_code, detail)
        body = response.json()
        candidates = body.get("candidates") or []
        if not candidates:
            raise OpenRouterEmptyResponseError("Gemini returned no candidates")
        content = "".join(
            part.get("text", "") for part in candidates[0].get("content", {}).get("parts", [])
        )
        if not content.strip():
            raise OpenRouterEmptyResponseError("Gemini returned an empty response")
        usage = body.get("usageMetadata") or {}
        prompt_tokens = int(usage.get("promptTokenCount") or 0)
        completion_tokens = int(usage.get("candidatesTokenCount") or 0)
        return ProviderResult(
            content=content,
            model=body.get("modelVersion") or requested_model,
            finish_reason=candidates[0].get("finishReason") or "stop",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=int(usage.get("totalTokenCount") or prompt_tokens + completion_tokens),
            raw=body,
        )

    async def stream(self, *, messages, model, temperature=0.7, max_tokens=None) -> AsyncIterator[str]:
        client = self._client_or_create()
        try:
            async with client.stream(
                "POST",
                f"{self.base_url}/models/{model}:streamGenerateContent",
                params={"key": self.api_key or "", "alt": "sse"},
                json=self._payload(messages, temperature, max_tokens, None),
            ) as response:
                if response.status_code >= 400:
                    body = await response.aread()
                    raise OpenRouterAPIError(
                        "Failed to stream from Gemini", response.status_code, body.decode("utf-8", "replace")[:500]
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
                    for candidate in event.get("candidates", []):
                        for part in candidate.get("content", {}).get("parts", []):
                            if part.get("text"):
                                yield part["text"]
        except httpx.TimeoutException as exc:
            raise OpenRouterTimeoutError("The LLM request timed out. Please try again.") from exc
        except httpx.HTTPError as exc:
            raise OpenRouterAPIError("Network error occurred", 503, str(exc)) from exc

    async def health_check(self) -> bool:
        try:
            response = await self._client_or_create().get(
                f"{self.base_url}/models", params={"key": self.api_key or ""}, timeout=10.0
            )
            return response.status_code < 500
        except Exception:
            return False