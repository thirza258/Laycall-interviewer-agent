"""Provider-independent LLM interface."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, AsyncIterator


@dataclass(frozen=True)
class ProviderCapabilities:
    streaming: bool = False
    structured_output: bool = False
    tool_calling: bool = False
    vision: bool = False
    max_context: int | None = None
    max_output: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "streaming": self.streaming,
            "structured_output": self.structured_output,
            "tool_calling": self.tool_calling,
            "vision": self.vision,
            "max_context": self.max_context,
            "max_output": self.max_output,
        }


@dataclass
class ProviderResult:
    content: str
    model: str
    finish_reason: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    retry_count: int = 0
    raw: dict[str, Any] = field(default_factory=dict)


class LLMProvider:
    name: str = "base"
    capabilities = ProviderCapabilities()

    async def generate(
        self,
        *,
        messages: list[dict[str, str]],
        model: str,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        response_format: dict[str, str] | None = None,
    ) -> ProviderResult:
        raise NotImplementedError

    async def stream(
        self,
        *,
        messages: list[dict[str, str]],
        model: str,
        temperature: float = 0.7,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        # Providers without native streaming fall back to one completion.
        result = await self.generate(
            messages=messages, model=model, temperature=temperature, max_tokens=max_tokens
        )
        yield result.content

    async def health_check(self) -> bool:
        return False

    async def close(self) -> None:
        pass


class ProviderConfigurationError(RuntimeError):
    pass