"""Interview state machine and lifecycle helpers."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.db.models.interview import INTERVIEW_TRANSITIONS, Interview, InterviewStatus


def can_transition(current: str, target: str) -> bool:
    return target in INTERVIEW_TRANSITIONS.get(current, set())


async def transition_interview(
    db: AsyncSession,
    interview: Interview,
    target: str,
    *,
    commit: bool = True,
) -> Interview:
    current = interview.status
    if current == target:
        return interview
    if not can_transition(current, target):
        raise ConflictError(
            f"Interview cannot move from {current!r} to {target!r}.", code="INVALID_STATE_TRANSITION"
        )
    now = datetime.now(timezone.utc)
    interview.status = target
    if target == InterviewStatus.IN_PROGRESS.value and interview.started_at is None:
        interview.started_at = now
    elif target == InterviewStatus.COMPLETED.value:
        interview.completed_at = interview.completed_at or now
    elif target == InterviewStatus.EVALUATED.value:
        interview.evaluated_at = interview.evaluated_at or now
        interview.evaluation_status = "completed"
    elif target == InterviewStatus.CANCELLED.value:
        interview.cancelled_at = now
    interview.version += 1
    if commit:
        await db.commit()
    return interview


def mark_preparing(interview: Interview) -> None:
    interview.status = InterviewStatus.PREPARING.value