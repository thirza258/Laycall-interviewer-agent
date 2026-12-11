"""Central model catalog and task-based routing metadata."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from app.core.config import get_settings
from app.core.security.context import openrouter_api_key_var


@dataclass(frozen=True)
class ModelSpec:
    provider: str
    model_id: str
    display_name: str
    context_window: int = 128000
    max_output_tokens: int = 8192
    streaming: bool = True
    tool_calling: bool = False
    structured_output: bool = False
    input_cost_per_million: float = 0.0
    output_cost_per_million: float = 0.0
    tags: tuple[str, ...] = field(default_factory=tuple)
    available: bool = True

    @property
    def key(self) -> str:
        return f"{self.provider}:{self.model_id}"

    def as_dict(self) -> dict:
        return {
            "provider": self.provider,
            "model": self.model_id,
            "display_name": self.display_name,
            "context_window": self.context_window,
            "max_output_tokens": self.max_output_tokens,
            "streaming": self.streaming,
            "tool_calling": self.tool_calling,
            "structured_output": self.structured_output,
            "input_cost_per_million": self.input_cost_per_million,
            "output_cost_per_million": self.output_cost_per_million,
            "tags": list(self.tags),
            "available": self.available,
        }


FREE_MODELS = (
    "openrouter/free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "dots-studio/dots-3-note-preview:free",
    "recursive/flint-v1.0:free",
    "liquid/lfm-3-1.7b:free",
    "baidu/ernie-5.5-flash-preview:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "google/gemma-4-26b-a4b-it:free",
    "google/gemma-4-31b-it:free",
)


def _catalog() -> list[ModelSpec]:
    settings = get_settings()
    models: list[ModelSpec] = []

    configured = settings.OPENROUTER_MODEL
    models.append(ModelSpec(
        provider="openrouter", model_id=configured,
        display_name=f"OpenRouter · {configured}", context_window=128000,
        max_output_tokens=8192, structured_output=True, tool_calling=True,
        input_cost_per_million=0.0, output_cost_per_million=0.0,
        tags=("default", "free" if configured.endswith(":free") else "paid"),
    ))
    for free_model in FREE_MODELS:
        if free_model != configured:
            models.append(ModelSpec(
                provider="openrouter", model_id=free_model,
                display_name=f"OpenRouter free · {free_model}", context_window=65536,
                max_output_tokens=8192, structured_output=True, tool_calling=True,
                tags=("free",), input_cost_per_million=0.0, output_cost_per_million=0.0,
            ))

    models.extend([
        ModelSpec(
            provider="openai", model_id="gpt-4o", display_name="GPT-4o",
            context_window=128000, max_output_tokens=16384, structured_output=True,
            tool_calling=True, input_cost_per_million=2.5, output_cost_per_million=10.0,
            tags=("quality", "balanced"),
        ),
        ModelSpec(
            provider="openai", model_id="gpt-4o-mini", display_name="GPT-4o mini",
            context_window=128000, max_output_tokens=16384, structured_output=True,
            tool_calling=True, input_cost_per_million=0.15, output_cost_per_million=0.6,
            tags=("cheap", "fast"),
        ),
        ModelSpec(
            provider="anthropic", model_id="claude-sonnet-5-5", display_name="Claude Sonnet 5.5",
            context_window=200000, max_output_tokens=16384, structured_output=False,
            tool_calling=True, input_cost_per_million=3.0, output_cost_per_million=15.0,
            tags=("quality", "balanced"),
        ),
        ModelSpec(
            provider="anthropic", model_id="claude-haiku-5-5", display_name="Claude Haiku 5.5",
            context_window=200000, max_output_tokens=8192, structured_output=False,
            tool_calling=True, input_cost_per_million=1.0, output_cost_per_million=5.0,
            tags=("fast",),
        ),
        ModelSpec(
            provider="gemini", model_id="gemini-2.5-pro", display_name="Gemini 2.5 Pro",
            context_window=1000000, max_output_tokens=8192, structured_output=True,
            tool_calling=True, input_cost_per_million=1.25, output_cost_per_million=10.0,
            tags=("quality",),
        ),
        ModelSpec(
            provider="gemini", model_id="gemini-2.5-flash", display_name="Gemini 2.5 Flash",
            context_window=1000000, max_output_tokens=8192, structured_output=True,
            tool_calling=True, input_cost_per_million=0.3, output_cost_per_million=2.5,
            tags=("cheap", "fast"),
        ),
    ])

    if settings.OLLAMA_BASE_URL:
        models.append(ModelSpec(
            provider="ollama", model_id="llama3.1", display_name="Ollama · llama3.1",
            context_window=128000, max_output_tokens=8192, structured_output=False,
            tool_calling=True, tags=("local", "cheap"),
        ))
    if settings.OPENAI_COMPATIBLE_BASE_URL:
        models.append(ModelSpec(
            provider=settings.OPENAI_COMPATIBLE_NAME or "openai-compatible",
            model_id="default", display_name=f"{settings.OPENAI_COMPATIBLE_NAME} · default",
            context_window=128000, max_output_tokens=8192, structured_output=True,
            tool_calling=True, tags=("custom",),
        ))
    return models


def list_models(provider: str | None = None) -> list[ModelSpec]:
    models = _catalog()
    if provider:
        models = [model for model in models if model.provider == provider]
    return models


def get_model(model_id: str) -> ModelSpec | None:
    for model in _catalog():
        if model.model_id == model_id:
            return model
    return None


def provider_configured(provider: str) -> bool:
    settings = get_settings()
    if provider == "openrouter":
        return bool(
            openrouter_api_key_var.get()
            or (settings.OPENROUTER_API_KEY and settings.OPENROUTER_API_KEY != "your_default_api_key")
        )
    if provider == "openai":
        return bool(settings.OPENAI_API_KEY)
    if provider == "anthropic":
        return bool(settings.ANTHROPIC_API_KEY)
    if provider == "gemini":
        return bool(settings.GEMINI_API_KEY)
    if provider == "ollama":
        return bool(settings.OLLAMA_BASE_URL)
    if provider == settings.OPENAI_COMPATIBLE_NAME:
        return bool(settings.OPENAI_COMPATIBLE_BASE_URL)
    return False


def infer_provider(model_id: str) -> str:
    settings = get_settings()
    spec = get_model(model_id)
    if spec is not None:
        return spec.provider
    lowered = model_id.lower()
    if lowered.startswith(("ollama:", "ollama/")):
        return "ollama"
    if lowered.startswith("claude"):
        return "anthropic"
    if lowered.startswith("gemini"):
        return "gemini"
    if lowered.startswith(("gpt-", "o1", "o3", "o4", "chatgpt")):
        return "openai"
    if settings.OPENAI_COMPATIBLE_BASE_URL and lowered.startswith(
        f"{settings.OPENAI_COMPATIBLE_NAME.lower()}:"
    ):
        return settings.OPENAI_COMPATIBLE_NAME
    return "openrouter"


# Task routing is intentionally configuration, not business logic.
TASK_DEFAULTS: dict[str, str] = {
    "question_generation": "default",
    "adaptive_follow_up": "default",
    "candidate_simulation": "default",
    "answer_evaluation": "default",
    "competency_evaluation": "default",
    "report_generation": "default",
    "career_coaching": "default",
    "resume_analysis": "default",
    "persona_generation": "default",
    "system_design_analysis": "default",
    "coding_evaluation": "default",
    "assessment_evaluation": "default",
    "roadmap_generation": "default",
    "general": "default",
}


def resolve_model(
    task: str | None,
    requested_model: str | None = None,
    *,
    preference_mode: str = "balanced",
    preferred_provider: str | None = None,
) -> str:
    settings = get_settings()
    from app.ai import settings as ai_settings

    if requested_model:
        return requested_model
    admin_task_model = ai_settings.task_model(task)
    if admin_task_model:
        return admin_task_model
    if task and task in settings.AI_TASK_MODELS:
        return settings.AI_TASK_MODELS[task]
    admin_default = ai_settings.get_routing().get("default_model")
    if admin_default and ai_settings.is_model_allowed(admin_default):
        return admin_default
    if settings.AI_DEFAULT_MODEL:
        return settings.AI_DEFAULT_MODEL

    priority = settings.AI_PROVIDER_PRIORITY
    if preferred_provider and provider_configured(preferred_provider):
        priority = [preferred_provider] + [p for p in priority if p != preferred_provider]

    models = [m for m in _catalog() if ai_settings.is_model_allowed(m.model_id)]
    available = [m for m in models if provider_configured(m.provider)]
    if not available:
        # OpenRouter is the intended default even before a real key is set;
        # callers get a clear provider error instead of a routing crash.
        return settings.OPENROUTER_MODEL

    if settings.OPENROUTER_FREE_ONLY:
        free = [m for m in available if m.provider == "openrouter" and "free" in m.tags]
        if free:
            return free[0].model_id

    if preference_mode == "cost":
        available.sort(key=lambda m: (m.input_cost_per_million + m.output_cost_per_million, m.provider))
    elif preference_mode == "quality":
        available.sort(key=lambda m: (-(m.input_cost_per_million + m.output_cost_per_million), m.provider))
    elif preference_mode == "latency":
        available.sort(key=lambda m: ("fast" not in m.tags, "cheap" not in m.tags, m.provider))
    else:
        available.sort(key=lambda m: (priority.index(m.provider) if m.provider in priority else 99, "default" not in m.tags))

    return available[0].model_id


def estimate_cost(model_id: str, prompt_tokens: int, completion_tokens: int) -> float:
    spec = get_model(model_id)
    if spec is None:
        return 0.0
    return (
        prompt_tokens / 1_000_000 * spec.input_cost_per_million
        + completion_tokens / 1_000_000 * spec.output_cost_per_million
    )