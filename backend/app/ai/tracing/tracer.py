"""LLM observability: one trace row per provider call.

Prompt and response content is never persisted. Metadata only.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.ai.model_registry import estimate_cost
from app.core.config import get_settings
from app.core.security.context import interview_id_var, job_id_var, request_id_var, user_id_var

logger = logging.getLogger(__name__)


@dataclass
class TraceRecord:
    trace_id: str
    provider: str
    model: str
    task_type: str = "general"
    prompt_id: str | None = None
    prompt_version: int | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0
    retry_count: int = 0
    status: str = "success"
    error_category: str | None = None
    user_id: str | None = None
    interview_id: int | None = None
    job_id: str | None = None
    request_id: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


def build_trace_record(
    *,
    trace_id: str,
    provider: str,
    model: str,
    task_type: str | None,
    prompt_id: str | None,
    prompt_version: int | None,
    input_tokens: int,
    output_tokens: int,
    latency_ms: float,
    status: str,
    error_category: str | None = None,
    retry_count: int = 0,
) -> TraceRecord:
    return TraceRecord(
        trace_id=trace_id,
        provider=provider,
        model=model,
        task_type=task_type or "general",
        prompt_id=prompt_id,
        prompt_version=prompt_version,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        latency_ms=round(latency_ms, 2),
        estimated_cost_usd=round(estimate_cost(model, input_tokens, output_tokens), 8),
        retry_count=retry_count,
        status=status,
        error_category=error_category,
        user_id=user_id_var.get(),
        interview_id=interview_id_var.get(),
        job_id=job_id_var.get(),
        request_id=request_id_var.get(),
    )


async def record_llm_trace(record: TraceRecord) -> None:
    settings = get_settings()
    if not settings.AI_TRACING_ENABLED:
        return
    # The test suite overrides the request session; a dedicated connection to
    # the process-wide engine would not see the per-test schema.
    if settings.IS_TESTING:
        return
    try:
        import uuid

        from app.db.models.ai import LLMTrace
        from app.db.models.billing import UsageEvent
        from app.db.session import AsyncSessionLocal

        async with AsyncSessionLocal() as db:
            db.add(LLMTrace(
                id=record.trace_id,
                trace_id=record.trace_id,
                request_id=record.request_id,
                user_id=record.user_id,
                interview_id=record.interview_id,
                job_id=record.job_id,
                provider=record.provider,
                model=record.model,
                task_type=record.task_type,
                prompt_id=record.prompt_id,
                prompt_version=record.prompt_version,
                input_tokens=record.input_tokens,
                output_tokens=record.output_tokens,
                latency_ms=record.latency_ms,
                estimated_cost_usd=record.estimated_cost_usd,
                retry_count=record.retry_count,
                status=record.status,
                error_category=record.error_category,
            ))
            if record.user_id:
                db.add(UsageEvent(
                    id=str(uuid.uuid4()),
                    user_id=record.user_id,
                    kind="llm_tokens",
                    quantity=record.input_tokens + record.output_tokens,
                    cost_usd=record.estimated_cost_usd,
                    meta={
                        "provider": record.provider,
                        "model": record.model,
                        "task": record.task_type,
                        "trace_id": record.trace_id,
                    },
                ))
            await db.commit()
    except Exception as exc:  # pragma: no cover - observability must not break AI calls
        logger.warning("Could not persist LLM trace %s: %s", record.trace_id, exc)


def error_category(exc: Exception) -> str:
    name = type(exc).__name__.lower()
    if "timeout" in name:
        return "timeout"
    if "rate" in name:
        return "rate_limit"
    if "truncated" in name:
        return "truncated"
    if "validation" in name:
        return "validation"
    if "empty" in name:
        return "empty_response"
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return f"http_{status}"
    return "provider_error"