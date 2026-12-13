"""Durable job records plus Redis/in-process execution."""
from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ConflictError
from app.db.models.job import Job, JobStatus

logger = logging.getLogger(__name__)

Handler = Callable[[AsyncSession, dict, Job], Awaitable[dict | None]]


class JobService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.settings = get_settings()

    async def enqueue(
        self,
        *,
        job_type: str,
        payload: dict[str, Any],
        user_id: str,
        idempotency_key: str | None = None,
        max_attempts: int | None = None,
        run_inline: bool | None = None,
    ) -> Job:
        if idempotency_key:
            existing = (await self.db.execute(
                select(Job).where(Job.user_id == user_id, Job.idempotency_key == idempotency_key)
            )).scalar_one_or_none()
            if existing is not None:
                return existing

        job = Job(
            id=str(uuid.uuid4()),
            user_id=user_id,
            type=job_type,
            payload=payload,
            status=JobStatus.QUEUED.value,
            max_attempts=max_attempts or self.settings.JOB_MAX_ATTEMPTS,
            idempotency_key=idempotency_key,
        )
        self.db.add(job)
        try:
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            existing = (await self.db.execute(
                select(Job).where(Job.user_id == user_id, Job.idempotency_key == idempotency_key)
            )).scalar_one()
            return existing
        await self.db.refresh(job)

        inline = self.settings.JOBS_INLINE if run_inline is None else run_inline
        if inline or not self.settings.REDIS_URL:
            await self.run_now(job)
        else:
            await push_job(job.id)
        return job

    async def run_now(self, job: Job) -> Job:
        handler = get_handler(job.type)
        if handler is None:
            await self._fail(job, f"No handler registered for job type {job.type!r}", retry=False)
            return job

        job.status = JobStatus.PROCESSING.value
        job.attempts += 1
        job.started_at = datetime.now(timezone.utc)
        job.progress = 5
        await self.db.commit()

        from app.core.security.context import openrouter_api_key_var, set_request_context

        set_request_context(user_id=job.user_id, job_id=job.id,
                           interview_id=job.payload.get("interview_id"))
        try:
            from app.core.security.ai_credentials import decrypt_openrouter_key
            from app.db.models.identity import UserProfile

            profile = (await self.db.execute(
                select(UserProfile).where(UserProfile.user_id == job.user_id)
            )).scalar_one_or_none()
            user_key = decrypt_openrouter_key(
                profile.openrouter_api_key_encrypted if profile else None
            )
            if user_key:
                openrouter_api_key_var.set(user_key)
            result = await handler(self.db, job.payload, job)
            job.status = JobStatus.COMPLETED.value
            job.result = result or {}
            job.progress = 100
            job.completed_at = datetime.now(timezone.utc)
            job.error = None
            await self.db.commit()
        except Exception as exc:
            logger.error("Job %s (%s) failed: %s", job.id, job.type, exc, exc_info=True)
            await self._fail(job, str(exc), retry=job.attempts < job.max_attempts)
        finally:
            from app.core.security.context import clear_request_context

            clear_request_context()
        return job

    async def _fail(self, job: Job, message: str, *, retry: bool) -> None:
        # Provider credentials, stack traces and raw payloads must not leak
        # through the status API.
        safe_message = message.splitlines()[0][:300]
        job.error = safe_message
        if retry:
            job.status = JobStatus.RETRYING.value
            job.progress = 0
            await self.db.commit()
            try:
                await push_job(job.id, delay_seconds=min(2 ** job.attempts, 30))
            except Exception as exc:
                logger.warning("Could not requeue job %s: %s", job.id, exc)
                job.status = JobStatus.FAILED.value
                await self.db.commit()
        else:
            job.status = JobStatus.FAILED.value
            job.completed_at = datetime.now(timezone.utc)
            await self.db.commit()

    async def cancel(self, job: Job) -> Job:
        if job.status in {JobStatus.COMPLETED.value, JobStatus.FAILED.value}:
            raise ConflictError("This job has already finished.")
        job.status = JobStatus.CANCELLED.value
        job.completed_at = datetime.now(timezone.utc)
        await self.db.commit()
        return job


async def push_job(job_id: str, delay_seconds: int = 0) -> None:
    settings = get_settings()
    if not settings.REDIS_URL:
        return
    from redis.asyncio import from_url

    redis = from_url(settings.REDIS_URL, decode_responses=True)
    try:
        if delay_seconds:
            import time

            await redis.zadd("laycall:jobs:delayed", {job_id: time.time() + delay_seconds})
        else:
            await redis.lpush("laycall:jobs", job_id)
    finally:
        await redis.aclose()


def get_handler(job_type: str) -> Handler | None:
    """Registry is imported lazily to avoid circular imports."""
    from app.services.job_handlers import HANDLERS

    return HANDLERS.get(job_type)