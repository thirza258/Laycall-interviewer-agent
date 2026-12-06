"""Unified LLM entry point used by agents and application services.

Existing code imports `OpenRouterClient` and `get_openrouter_client`; those
names remain as compatibility aliases for the provider-independent router.
"""
from __future__ import annotations

import logging
import time
import uuid
from contextvars import ContextVar
from functools import lru_cache
from typing import AsyncIterator

from app.ai.model_registry import (
    get_model,
    infer_provider,
    provider_configured,
    resolve_model,
)
from app.ai.prompts.defaults import BUILTIN_PROMPTS
from app.ai.providers.base import ProviderConfigurationError
from app.ai.providers.registry import configured_providers, get_provider
from app.ai.tracing.tracer import build_trace_record, error_category, record_llm_trace
from app.core.config import get_settings
from app.llm.exceptions import OpenRouterAPIError
from app.llm.models import LLMRequest, LLMResponse, LLMUsage

logger = logging.getLogger(__name__)
_BACKGROUND_TASKS: set = set()


def _provider_models(exclude: set[str]) -> list[tuple[str, str]]:
    """Default model for each configured provider, in configured priority."""
    settings = get_settings()
    pairs: list[tuple[str, str]] = []
    for provider in settings.AI_PROVIDER_PRIORITY:
        if provider in exclude or not provider_configured(provider):
            continue
        if provider == "openrouter":
            pairs.append((provider, settings.OPENROUTER_MODEL))
        elif provider == "openai":
            pairs.append((provider, "gpt-4o-mini"))
        elif provider == "anthropic":
            pairs.append((provider, "claude-haiku-5-5"))
        elif provider == "gemini":
            pairs.append((provider, "gemini-2.5-flash"))
        elif provider == "ollama":
            pairs.append((provider, "llama3.1"))
    return pairs


class LLMRouter:
    def __init__(self) -> None:
        self.settings = get_settings()

    async def generate_completion(self, request: LLMRequest) -> LLMResponse:
        from app.ai import settings as ai_settings
        from app.core.security.context import ai_preference_mode_var, ai_preferred_provider_var

        if request.model and not ai_settings.is_model_allowed(request.model):
            raise OpenRouterAPIError(
                "This model is disabled by the administrator.", 403, request.model
            )
        model = resolve_model(
            request.task,
            request.model,
            preference_mode=ai_preference_mode_var.get(),
            preferred_provider=ai_preferred_provider_var.get(),
        )
        explicit = bool(request.model)
        provider_name = infer_provider(model)
        trace_id = str(uuid.uuid4())
        started = time.perf_counter()

        try:
            result = await get_provider(provider_name).generate(
                messages=request.messages,
                model=model,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                response_format=request.response_format,
            )
            from app.ai.model_registry import infer_provider as _infer

            actual_provider = _infer(result.model) if result.model != model else provider_name
            self._trace(
                trace_id=trace_id, provider=actual_provider, model=result.model,
                request=request, result=result, started=started, status="success",
                retry_count=getattr(result, "retry_count", 0),
            )
            return LLMResponse(
                content=result.content,
                model=result.model,
                finish_reason=result.finish_reason,
                usage=LLMUsage(
                    prompt_tokens=result.prompt_tokens,
                    completion_tokens=result.completion_tokens,
                    total_tokens=result.total_tokens,
                ),
                provider=actual_provider,
                trace_id=trace_id,
                prompt_id=request.prompt_id,
                prompt_version=request.prompt_version,
            )
        except Exception as first_error:
            if (
                not explicit
                and self.settings.AI_CROSS_PROVIDER_FALLBACK
                and not isinstance(first_error, ProviderConfigurationError)
            ):
                for fallback_provider, fallback_model in _provider_models({provider_name}):
                    try:
                        logger.warning("Provider %s failed (%s); trying %s/%s",
                                       provider_name, first_error, fallback_provider, fallback_model)
                        result = await get_provider(fallback_provider).generate(
                            messages=request.messages, model=fallback_model,
                            temperature=request.temperature, max_tokens=request.max_tokens,
                            response_format=request.response_format,
                        )
                        self._trace(
                            trace_id=trace_id, provider=fallback_provider, model=result.model,
                            request=request, result=result, started=started, status="success",
                            retry_count=1 + getattr(result, "retry_count", 0),
                        )
                        return LLMResponse(
                            content=result.content, model=result.model,
                            finish_reason=result.finish_reason,
                            usage=LLMUsage(
                                prompt_tokens=result.prompt_tokens,
                                completion_tokens=result.completion_tokens,
                                total_tokens=result.total_tokens,
                            ),
                            provider=fallback_provider, trace_id=trace_id,
                            prompt_id=request.prompt_id, prompt_version=request.prompt_version,
                        )
                    except Exception as fallback_error:
                        first_error = fallback_error
                        continue

            self._trace(
                trace_id=trace_id, provider=provider_name, model=model,
                request=request, result=None, started=started, status="failed",
                error=first_error,
            )
            if isinstance(first_error, ProviderConfigurationError):
                raise OpenRouterAPIError(
                    "No configured LLM provider could serve this request.", 503, str(first_error)
                ) from first_error
            if isinstance(first_error, (OpenRouterAPIError,)) or type(first_error).__module__.startswith("app.llm"):
                raise
            raise OpenRouterAPIError("LLM provider failed", 502, str(first_error)) from first_error

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        model = resolve_model(request.task, request.model)
        provider_name = infer_provider(model)
        async for chunk in get_provider(provider_name).stream(
            messages=request.messages,
            model=model,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
        ):
            yield chunk

    async def health_check(self) -> dict[str, bool]:
        results: dict[str, bool] = {}
        for name in configured_providers():
            try:
                results[name] = await get_provider(name).health_check()
            except Exception:
                results[name] = False
        return results

    async def close(self) -> None:
        from app.ai.providers.registry import close_providers

        await close_providers()

    def _trace(self, *, trace_id, provider, model, request, result, started, status, error=None, retry_count=0):
        prompt_version = request.prompt_version
        if request.prompt_id and prompt_version is None:
            definition = BUILTIN_PROMPTS.get(request.prompt_id)
            prompt_version = definition.version if definition else None
        record = build_trace_record(
            trace_id=trace_id,
            provider=provider,
            model=model,
            task_type=request.task,
            prompt_id=request.prompt_id,
            prompt_version=prompt_version,
            input_tokens=result.prompt_tokens if result else 0,
            output_tokens=result.completion_tokens if result else 0,
            latency_ms=(time.perf_counter() - started) * 1000,
            status=status,
            error_category=error_category(error) if error else None,
            retry_count=retry_count,
        )
        import asyncio

        try:
            task = asyncio.get_running_loop().create_task(record_llm_trace(record))
            _BACKGROUND_TASKS.add(task)
            task.add_done_callback(_BACKGROUND_TASKS.discard)
        except RuntimeError:
            # No loop (CLI use); write synchronously through a fresh loop.
            import asyncio as _asyncio

            _asyncio.run(record_llm_trace(record))


# Compatibility aliases. New code should use LLMRouter / get_llm.
OpenRouterClient = LLMRouter

_override: ContextVar[LLMRouter | None] = ContextVar("llm_client_override", default=None)


def set_llm_override(client: LLMRouter | None):
    """Inject a client for tests or an isolated worker context."""
    return _override.set(client)


def reset_llm_override(token) -> None:
    _override.reset(token)


@lru_cache(maxsize=1)
def _cached_client() -> LLMRouter:
    return LLMRouter()


def get_openrouter_client() -> LLMRouter:
    override = _override.get()
    if override is not None:
        return override
    return _cached_client()


get_openrouter_client.cache_info = _cached_client.cache_info  # type: ignore[attr-defined]
get_openrouter_client.cache_clear = _cached_client.cache_clear  # type: ignore[attr-defined]
get_llm = get_openrouter_client