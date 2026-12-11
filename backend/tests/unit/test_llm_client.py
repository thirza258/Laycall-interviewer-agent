import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.ai.providers.openrouter import OpenRouterProvider
from app.llm.client import LLMRouter
from app.llm.exceptions import (
    OpenRouterAPIError,
    OpenRouterEmptyResponseError,
    OpenRouterRateLimitError,
    OpenRouterTimeoutError,
    OpenRouterTruncatedError,
)
from app.llm.models import LLMRequest


def _response(content='{"answer": "yes"}', finish_reason="stop", model="test-model",
              choices=True, error=None, prompt_tokens=10, completion_tokens=5):
    payload = {
        "model": model,
        "choices": [
            {"message": {"content": content}, "finish_reason": finish_reason}
        ] if choices else [],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }
    if error is not None:
        payload["error"] = error
    return httpx.Response(200, json=payload)


def make_provider(**kwargs) -> OpenAICompatibleProvider:
    provider = OpenAICompatibleProvider(
        name="test", base_url="https://example.test/v1", api_key="secret",
        max_retries=1, timeout=90, connect_timeout=5,
    )
    for key, value in kwargs.items():
        setattr(provider, key, value)
    return provider


class TestOpenAICompatibleProvider:
    @pytest.mark.asyncio
    async def test_generate_success(self):
        seen = {}

        def handler(request):
            seen["auth"] = request.headers.get("authorization")
            seen["body"] = json.loads(request.content)
            return _response()

        provider = make_provider()
        provider._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        result = await provider.generate(
            messages=[{"role": "user", "content": "hi"}], model="test-model"
        )
        await provider.close()

        assert result.content == '{"answer": "yes"}'
        assert result.model == "test-model"
        assert result.prompt_tokens == 10
        assert seen["auth"] == "Bearer secret"
        assert seen["body"]["model"] == "test-model"

    @pytest.mark.asyncio
    async def test_timeout_is_normalized(self):
        def handler(request):
            raise httpx.ReadTimeout("slow", request=request)

        provider = make_provider(max_retries=1)
        provider._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with pytest.raises(OpenRouterTimeoutError):
            await provider.generate(messages=[{"role": "user", "content": "hi"}], model="m")
        await provider.close()

    @pytest.mark.asyncio
    async def test_rate_limit_is_normalized(self):
        provider = make_provider()
        provider._client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(429, json={}))
        )
        with pytest.raises(OpenRouterRateLimitError):
            await provider.generate(messages=[{"role": "user", "content": "hi"}], model="m")
        await provider.close()

    @pytest.mark.asyncio
    async def test_http_error_keeps_status(self):
        provider = make_provider()
        provider._client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(500, text="boom"))
        )
        with pytest.raises(OpenRouterAPIError) as exc_info:
            await provider.generate(messages=[{"role": "user", "content": "hi"}], model="m")
        assert exc_info.value.status_code == 500
        await provider.close()

    @pytest.mark.asyncio
    async def test_empty_choices_is_an_empty_response(self):
        provider = make_provider()
        provider._client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: _response(choices=False))
        )
        with pytest.raises(OpenRouterEmptyResponseError):
            await provider.generate(messages=[{"role": "user", "content": "hi"}], model="m")
        await provider.close()

    @pytest.mark.asyncio
    async def test_truncated_json_names_the_cause(self):
        provider = make_provider()
        provider._client = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: _response(content='{"partial":', finish_reason="length")
            )
        )
        with pytest.raises(OpenRouterTruncatedError):
            await provider.generate(messages=[{"role": "user", "content": "hi"}], model="m")
        await provider.close()

    @pytest.mark.asyncio
    async def test_parseable_truncated_content_is_kept(self):
        provider = make_provider()
        provider._client = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: _response(content='{"answer": "ok"} trailing', finish_reason="length")
            )
        )
        result = await provider.generate(messages=[{"role": "user", "content": "hi"}], model="m")
        assert result.content.startswith('{"answer"')
        await provider.close()

    @pytest.mark.asyncio
    async def test_inline_rate_limit_is_not_retried(self):
        provider = make_provider()
        calls = {"count": 0}

        def handler(request):
            calls["count"] += 1
            return _response(error={"code": 429, "message": "slow down"})

        provider._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with pytest.raises(OpenRouterRateLimitError):
            await provider.generate(messages=[{"role": "user", "content": "hi"}], model="m")
        assert calls["count"] == 1
        await provider.close()


class TestOpenRouterPolicy:
    def make_openrouter(self, **kwargs) -> OpenRouterProvider:
        provider = OpenRouterProvider()
        provider.max_retries = 1
        for key, value in kwargs.items():
            setattr(provider, key, value)
        return provider

    @pytest.mark.asyncio
    async def test_configured_paid_model_is_respected(self):
        seen = []

        def handler(request):
            seen.append(json.loads(request.content)["model"])
            return _response(model=json.loads(request.content)["model"])

        provider = self.make_openrouter(fallback_to_free=False)
        provider._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        result = await provider.generate(
            messages=[{"role": "user", "content": "hi"}], model="paid/model"
        )
        await provider.close()
        assert seen == ["paid/model"]
        assert result.model == "paid/model"

    @pytest.mark.asyncio
    async def test_free_only_policy_shuffles_free_models(self):
        seen = []

        def handler(request):
            seen.append(json.loads(request.content)["model"])
            return _response(model=seen[-1])

        provider = self.make_openrouter(free_only=True)
        provider._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch("app.ai.providers.openrouter.get_shuffled_free_models",
                   return_value=["free/one:free"]):
            await provider.generate(
                messages=[{"role": "user", "content": "hi"}], model="paid/model"
            )
        await provider.close()
        assert seen == ["free/one:free"]

    @pytest.mark.asyncio
    async def test_failure_falls_back_to_shuffled_free_model(self):
        seen = []

        def handler(request):
            model = json.loads(request.content)["model"]
            seen.append(model)
            if model == "paid/model":
                return httpx.Response(402, json={"error": {"message": "credits exhausted"}})
            return _response(model=model)

        provider = self.make_openrouter(fallback_to_free=True)
        provider._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch("app.ai.providers.openrouter.get_shuffled_free_models",
                   return_value=["free/one:free"]):
            result = await provider.generate(
                messages=[{"role": "user", "content": "hi"}], model="paid/model"
            )
        await provider.close()
        assert seen == ["paid/model", "free/one:free"]
        assert result.model == "free/one:free"

    def test_client_timeout_allows_slow_completions(self):
        provider = OpenRouterProvider()
        assert provider.timeout >= 60.0
        assert provider.connect_timeout <= 15.0

    def test_default_headers(self):
        provider = OpenRouterProvider()
        assert "HTTP-Referer" in provider.extra_headers
        assert provider.extra_headers["X-Title"] == "Laycall Interviewer"

    @pytest.mark.asyncio
    async def test_request_scoped_user_key_overrides_server_key(self):
        from app.core.security.context import openrouter_api_key_var

        seen = {}

        def handler(request):
            seen["auth"] = request.headers.get("authorization")
            return _response(model="free/model")

        def mock_client(_provider):
            return httpx.AsyncClient(transport=httpx.MockTransport(handler))

        provider = OpenRouterProvider(api_key="server-key")
        token = openrouter_api_key_var.set("sk-or-v1-user-owned-key")
        try:
            with patch.object(OpenAICompatibleProvider, "_client_or_create", mock_client):
                await provider.generate(
                    messages=[{"role": "user", "content": "hi"}], model="free/model"
                )
        finally:
            openrouter_api_key_var.reset(token)
        assert seen["auth"] == "Bearer sk-or-v1-user-owned-key"


class TestLLMRouter:
    @pytest.mark.asyncio
    async def test_explicit_model_is_passed_to_provider(self):
        from app.ai.providers.base import ProviderResult

        fake = AsyncMock()
        fake.generate = AsyncMock(return_value=ProviderResult(
            content='{"ok": true}', model="explicit/model", finish_reason="stop",
            prompt_tokens=3, completion_tokens=4, total_tokens=7,
        ))
        router = LLMRouter()
        with patch("app.llm.client.get_provider", return_value=fake):
            response = await router.generate_completion(LLMRequest(
                messages=[{"role": "user", "content": "hi"}],
                model="explicit/model",
            ))
        assert response.content == '{"ok": true}'
        assert fake.generate.call_args.kwargs["model"] == "explicit/model"

    @pytest.mark.asyncio
    async def test_provider_failure_is_normalized(self):
        fake = AsyncMock()
        fake.generate = AsyncMock(side_effect=RuntimeError("down"))
        router = LLMRouter()
        with patch("app.llm.client.get_provider", return_value=fake), \
             patch.object(router.settings, "AI_CROSS_PROVIDER_FALLBACK", False):
            with pytest.raises(OpenRouterAPIError):
                await router.generate_completion(LLMRequest(
                    messages=[{"role": "user", "content": "hi"}],
                    model="explicit/model",
                ))


def test_get_client_is_cached():
    from app.llm.client import get_openrouter_client

    get_openrouter_client.cache_clear()
    assert get_openrouter_client() is get_openrouter_client()
    get_openrouter_client.cache_clear()