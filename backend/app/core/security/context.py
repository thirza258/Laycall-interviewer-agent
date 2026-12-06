"""Request-scoped context used by tracing and audit logging."""
from __future__ import annotations

from contextvars import ContextVar

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
user_id_var: ContextVar[str | None] = ContextVar("user_id", default=None)
job_id_var: ContextVar[str | None] = ContextVar("job_id", default=None)
interview_id_var: ContextVar[int | None] = ContextVar("interview_id", default=None)
ai_preference_mode_var: ContextVar[str] = ContextVar("ai_preference_mode", default="balanced")
ai_preferred_provider_var: ContextVar[str | None] = ContextVar("ai_preferred_provider", default=None)
openrouter_api_key_var: ContextVar[str | None] = ContextVar("openrouter_api_key", default=None)


def set_request_context(*, request_id: str | None = None, user_id: str | None = None,
                        job_id: str | None = None, interview_id: int | None = None) -> None:
    if request_id is not None:
        request_id_var.set(request_id)
    if user_id is not None:
        user_id_var.set(user_id)
    if job_id is not None:
        job_id_var.set(job_id)
    if interview_id is not None:
        interview_id_var.set(interview_id)


def clear_request_context() -> None:
    request_id_var.set(None)
    user_id_var.set(None)
    job_id_var.set(None)
    interview_id_var.set(None)
    ai_preference_mode_var.set("balanced")
    ai_preferred_provider_var.set(None)