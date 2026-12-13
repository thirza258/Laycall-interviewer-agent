"""Provider construction and lifecycle."""
from __future__ import annotations

import logging

from app.ai.model_registry import provider_configured
from app.ai.providers.anthropic import AnthropicProvider
from app.ai.providers.base import LLMProvider, ProviderConfigurationError
from app.ai.providers.gemini import GeminiProvider
from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.ai.providers.openrouter import OpenRouterProvider
from app.core.config import get_settings

logger = logging.getLogger(__name__)

_PROVIDERS: dict[str, LLMProvider] = {}


def build_provider(name: str) -> LLMProvider:
    settings = get_settings()
    if name == "openrouter":
        return OpenRouterProvider()
    if name == "openai":
        if not settings.OPENAI_API_KEY:
            raise ProviderConfigurationError("OPENAI_API_KEY is not configured.")
        return OpenAICompatibleProvider(
            name="openai", base_url=settings.OPENAI_BASE_URL, api_key=settings.OPENAI_API_KEY,
            timeout=settings.OPENROUTER_TIMEOUT, connect_timeout=settings.OPENROUTER_CONNECT_TIMEOUT,
        )
    if name == "anthropic":
        if not settings.ANTHROPIC_API_KEY:
            raise ProviderConfigurationError("ANTHROPIC_API_KEY is not configured.")
        return AnthropicProvider()
    if name == "gemini":
        if not settings.GEMINI_API_KEY:
            raise ProviderConfigurationError("GEMINI_API_KEY is not configured.")
        return GeminiProvider()
    if name == "ollama":
        if not settings.OLLAMA_BASE_URL:
            raise ProviderConfigurationError("OLLAMA_BASE_URL is not configured.")
        base = settings.OLLAMA_BASE_URL.rstrip("/")
        if not base.endswith("/v1"):
            base += "/v1"
        return OpenAICompatibleProvider(name="ollama", base_url=base, api_key=None, extra_headers={})
    if name == (settings.OPENAI_COMPATIBLE_NAME or "openai-compatible"):
        if not settings.OPENAI_COMPATIBLE_BASE_URL:
            raise ProviderConfigurationError("OPENAI_COMPATIBLE_BASE_URL is not configured.")
        return OpenAICompatibleProvider(
            name=name,
            base_url=settings.OPENAI_COMPATIBLE_BASE_URL,
            api_key=settings.OPENAI_COMPATIBLE_API_KEY,
        )
    raise ProviderConfigurationError(f"Unknown provider {name!r}")


def get_provider(name: str) -> LLMProvider:
    if name not in _PROVIDERS:
        _PROVIDERS[name] = build_provider(name)
    return _PROVIDERS[name]


def configured_providers() -> list[str]:
    settings = get_settings()
    names = ["openrouter", "openai", "anthropic", "gemini", "ollama"]
    if settings.OPENAI_COMPATIBLE_BASE_URL:
        names.append(settings.OPENAI_COMPATIBLE_NAME or "openai-compatible")
    return [name for name in names if provider_configured(name)]


async def close_providers() -> None:
    for provider in _PROVIDERS.values():
        try:
            await provider.close()
        except Exception as exc:  # pragma: no cover
            logger.warning("Failed to close provider %s: %s", provider.name, exc)
    _PROVIDERS.clear()