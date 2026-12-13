"""OpenAI chat-completions compatible providers (OpenAI, Ollama, generic)."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, AsyncIterator

import httpx

from app.ai.providers.base import LLMProvider, ProviderCapabilities, ProviderConfigurationError, ProviderResult
from app.core.config import get_settings
from app.llm.exceptions import (
    OpenRouterAPIError,
    OpenRouterEmptyResponseError,
    OpenRouterRateLimitError,
    OpenRouterTimeoutError,
    OpenRouterTruncatedError,
    OpenRouterValidationError,
)

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = {408, 409, 429, 500, 502, 503, 504, 520, 522, 524}


def is_parseable_json(content: str) -> bool:
    text = content.strip()
    for candidate in (text, text[text.find("{"): text.rfind("}") + 1]):
        if not candidate:
            continue
        try:
            json.loads(candidate)
            return True
        except ValueError:
            continue
    return False


class OpenAICompatibleProvider(LLMProvider):
    name = "openai-compatible"
    capabilities = ProviderCapabilities(
        streaming=True, structured_output=True, tool_calling=True, max_context=128000, max_output=16384
    )

    def __init__(
        self,
        *,
        name: str,
        base_url: str,
        api_key: str | None,
        extra_headers: dict[str, str] | None = None,
        timeout: float | None = None,
        connect_timeout: float | None = None,
        max_retries: int | None = None,
    ):
        settings = get_settings()
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.extra_headers = extra_headers or {}
        self.timeout = timeout or settings.OPENROUTER_TIMEOUT
        self.connect_timeout = connect_timeout or settings.OPENROUTER_CONNECT_TIMEOUT
        self.max_retries = max(1, max_retries or settings.OPENROUTER_MAX_RETRIES)
        self._client: httpx.AsyncClient | None = None

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", **self.extra_headers}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _client_or_create(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.timeout, connect=self.connect_timeout),
                headers=self._headers(),
            )
        return self._client

    async def close(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._client = None

    def _payload(
        self,
        messages: list[dict[str, str]],
        model: str,
        temperature: float,
        max_tokens: int | None,
        response_format: dict[str, str] | None,
        *,
        stream: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if response_format is not None:
            payload["response_format"] = response_format
        if stream:
            payload["stream"] = True
        return payload

    async def generate(
        self,
        *,
        messages: list[dict[str, str]],
        model: str,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        response_format: dict[str, str] | None = None,
    ) -> ProviderResult:
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                response = await self._client_or_create().post(
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json=self._payload(messages, model, temperature, max_tokens, response_format),
                )
                result = self._build_result(response, model)
                result.retry_count = attempt - 1
                return result
            except httpx.TimeoutException as exc:
                last_error = OpenRouterTimeoutError("The LLM request timed out. Please try again.")
                if attempt >= self.max_retries:
                    raise last_error from exc
                await asyncio.sleep(min(2 ** (attempt - 1), 8) + 0.1 * attempt)
            except httpx.HTTPError as exc:
                last_error = OpenRouterAPIError("Network error occurred", 503, str(exc))
                if attempt >= self.max_retries:
                    raise last_error from exc
                await asyncio.sleep(min(2 ** (attempt - 1), 8) + 0.1 * attempt)
            except OpenRouterRateLimitError:
                raise
            except (OpenRouterTimeoutError, OpenRouterAPIError, OpenRouterEmptyResponseError,
                    OpenRouterTruncatedError) as exc:
                last_error = exc
                status = getattr(exc, "status_code", None)
                retryable = isinstance(exc, (OpenRouterTimeoutError, OpenRouterEmptyResponseError)) or (
                    isinstance(status, int) and status in RETRYABLE_STATUS_CODES
                )
                if not retryable or attempt >= self.max_retries:
                    raise
                delay = min(2 ** (attempt - 1), 8) + (0.1 * attempt)
                logger.warning("%s attempt %s/%s failed (%s); retrying in %.1fs",
                               self.name, attempt, self.max_retries, exc, delay)
                await asyncio.sleep(delay)
        raise last_error or OpenRouterAPIError("LLM provider failed", 502)

    def _build_result(self, response: Any, requested_model: str) -> ProviderResult:
        if response.status_code == 429:
            raise OpenRouterRateLimitError("Rate limit exceeded. Please wait before trying again.")
        if response.status_code in {408, 504}:
            raise OpenRouterTimeoutError("The LLM request timed out. Please try again.")
        if response.status_code >= 400:
            detail = response.text[:500]
            logger.error("%s returned HTTP %s: %s", self.name, response.status_code, detail)
            raise OpenRouterAPIError("Failed to get response from LLM", response.status_code, detail)

        try:
            body = response.json()
        except ValueError as exc:
            raise OpenRouterValidationError("Invalid JSON response from LLM provider.") from exc

        inline_error = body.get("error") if isinstance(body, dict) else None
        if inline_error:
            self._raise_for_inline_error(inline_error, requested_model)

        choices = body.get("choices") if isinstance(body, dict) else None
        if not choices:
            raise OpenRouterEmptyResponseError(f"Response from {requested_model} contained no choices")

        choice = choices[0]
        message = choice.get("message") or {}
        content = message.get("content") or message.get("reasoning") or ""
        finish_reason = choice.get("finish_reason") or "unknown"
        if not isinstance(content, str) or not content.strip():
            raise OpenRouterEmptyResponseError(
                f"Response from {requested_model} contained empty content (finish_reason={finish_reason})"
            )

        if finish_reason == "length" and not is_parseable_json(content):
            usage = body.get("usage") or {}
            raise OpenRouterTruncatedError(
                f"The model hit its token limit before finishing "
                f"(model={body.get('model') or requested_model}, "
                f"completion_tokens={usage.get('completion_tokens', 'unknown')}). "
                "Increase max_tokens for this request."
            )

        usage = body.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        return ProviderResult(
            content=content,
            model=body.get("model") or requested_model,
            finish_reason=finish_reason,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=int(usage.get("total_tokens") or prompt_tokens + completion_tokens),
            raw=body,
        )

    def _raise_for_inline_error(self, inline_error: Any, model: str) -> None:
        if isinstance(inline_error, dict):
            code = inline_error.get("code")
            message = inline_error.get("message", str(inline_error))
        else:
            code = getattr(inline_error, "code", None)
            message = getattr(inline_error, "message", str(inline_error))
        try:
            status_code = int(code)
        except (TypeError, ValueError):
            status_code = 502
        if status_code == 429:
            raise OpenRouterRateLimitError("Rate limit exceeded. Please wait before trying again.")
        if status_code in RETRYABLE_STATUS_CODES:
            raise OpenRouterEmptyResponseError(f"Upstream error {status_code} from {model}: {message}")
        raise OpenRouterAPIError("Failed to get response from LLM", status_code, str(message))

    async def stream(
        self,
        *,
        messages: list[dict[str, str]],
        model: str,
        temperature: float = 0.7,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        client = self._client_or_create()
        try:
            async with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json=self._payload(messages, model, temperature, max_tokens, None, stream=True),
            ) as response:
                if response.status_code >= 400:
                    body = await response.aread()
                    raise OpenRouterAPIError(
                        "Failed to stream response from LLM", response.status_code, body.decode("utf-8", "replace")[:500]
                    )
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    try:
                        chunk = json.loads(data)
                    except ValueError:
                        continue
                    if isinstance(chunk, dict) and chunk.get("error"):
                        self._raise_for_inline_error(chunk["error"], model)
                    for choice in chunk.get("choices", []):
                        content = (choice.get("delta") or {}).get("content")
                        if content:
                            yield content
        except httpx.TimeoutException as exc:
            raise OpenRouterTimeoutError("The LLM request timed out. Please try again.") from exc
        except httpx.HTTPError as exc:
            raise OpenRouterAPIError("Network error occurred", 503, str(exc)) from exc

    async def health_check(self) -> bool:
        try:
            client = self._client_or_create()
            response = await client.get(
                f"{self.base_url}/models",
                timeout=httpx.Timeout(10.0, connect=5.0),
            )
            return response.status_code < 500
        except Exception:
            return False