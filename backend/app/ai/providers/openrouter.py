"""OpenRouter provider with an explicit free-model fallback policy."""
from __future__ import annotations

import logging
import random
from typing import Any

from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.core.config import get_settings
from app.core.security.context import openrouter_api_key_var

logger = logging.getLogger(__name__)

FREE_OPENROUTER_MODELS = [
    "openrouter/free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "dots-studio/dots-3-note-preview:free",
    "recursive/flint-v1.0:free",
    "liquid/lfm-3-1.7b:free",
    "baidu/ernie-5.5-flash-preview:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "google/gemma-4-26b-a4b-it:free",
    "google/gemma-4-31b-it:free",
]


def get_shuffled_free_models() -> list[str]:
    models = list(FREE_OPENROUTER_MODELS)
    random.shuffle(models)
    return models


def is_credit_exhausted_error(exc_or_status: Any, message: str = "") -> bool:
    code = None
    if isinstance(exc_or_status, int):
        code = exc_or_status
    else:
        for attr in ("status_code", "http_status", "code"):
            value = getattr(exc_or_status, attr, None)
            if isinstance(value, int):
                code = value
                break
        if code is None and hasattr(exc_or_status, "response"):
            code = getattr(getattr(exc_or_status, "response", None), "status_code", None)

    text = f"{exc_or_status} {message}".lower()
    if code == 402:
        return True
    if "rate limit" in text and not any(key in text for key in ("credit", "payment", "balance")):
        return False
    return any(key in text for key in (
        "402", "credit", "payment required", "run out of credits", "insufficient balance",
        "insufficient credits", "insufficient_quota", "exceeded your current quota", "out of credit",
    ))


class OpenRouterProvider(OpenAICompatibleProvider):
    name = "openrouter"

    def __init__(self, *, api_key: str | None = None) -> None:
        settings = get_settings()
        super().__init__(
            name="openrouter",
            base_url=settings.OPENROUTER_BASE_URL,
            api_key=api_key or settings.OPENROUTER_API_KEY,
            extra_headers={
                "HTTP-Referer": "https://interview.nevatal.id",
                "X-Title": "Laycall Interviewer",
            },
            timeout=settings.OPENROUTER_TIMEOUT,
            connect_timeout=settings.OPENROUTER_CONNECT_TIMEOUT,
            max_retries=settings.OPENROUTER_MAX_RETRIES,
        )
        self.free_only = settings.OPENROUTER_FREE_ONLY
        self.fallback_to_free = settings.OPENROUTER_FALLBACK_TO_FREE

    async def generate(
        self,
        *,
        messages: list[dict[str, str]],
        model: str,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        response_format: dict[str, str] | None = None,
    ):
        user_key = openrouter_api_key_var.get()
        if user_key and user_key != self.api_key:
            provider = OpenRouterProvider(api_key=user_key)
            try:
                return await provider.generate(
                    messages=messages,
                    model=model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format=response_format,
                )
            finally:
                await provider.close()

        primary = model
        models_to_try: list[str] = []
        if self.free_only:
            models_to_try = get_shuffled_free_models()
        else:
            models_to_try = [primary]
            if self.fallback_to_free:
                models_to_try += [m for m in get_shuffled_free_models() if m != primary]

        last_error: Exception | None = None
        for index, current in enumerate(models_to_try):
            try:
                result = await super().generate(
                    messages=messages,
                    model=current,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format=response_format,
                )
                if index > 0:
                    logger.info("OpenRouter fell back from %s to %s", primary, current)
                result.retry_count += index
                return result
            except Exception as exc:
                last_error = exc
                if isinstance(exc, KeyboardInterrupt):
                    raise
                should_fallback = index < len(models_to_try) - 1
                logger.warning("OpenRouter model %s failed: %s", current, exc)
                if not should_fallback:
                    raise
                continue
        raise last_error or RuntimeError("OpenRouter request failed")