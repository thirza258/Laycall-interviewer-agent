"""Job status API with polling and server-sent events."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security.deps import require_verified_user
from app.core.security.permissions import get_job_for_user
from app.db.models.identity import User
from app.db.models.job import Job, JobStatus
from app.db.session import get_db
from app.services.job_service import JobService

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])

TERMINAL = {JobStatus.COMPLETED.value, JobStatus.FAILED.value, JobStatus.CANCELLED.value}


class JobResponse(BaseModel):
    id: str
    type: str
    status: str
    progress: int
    result: dict | None = None
    error: str | None = None
    attempts: int
    max_attempts: int
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


def _response(job: Job) -> JobResponse:
    return JobResponse(
        id=job.id, type=job.type, status=job.status, progress=job.progress,
        result=job.result, error=job.error, attempts=job.attempts,
        max_attempts=job.max_attempts, created_at=job.created_at,
        started_at=job.started_at, completed_at=job.completed_at,
    )


@router.get("", response_model=dict)
async def list_jobs(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                    db: AsyncSession = Depends(get_db),
                    user: User = Depends(require_verified_user)):
    from sqlalchemy import func

    total = (await db.execute(
        select(func.count(Job.id)).where(Job.user_id == user.id)
    )).scalar_one()
    rows = (await db.execute(
        select(Job).where(Job.user_id == user.id).order_by(Job.created_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()
    return {"items": [_response(job).model_dump() for job in rows], "total": total}


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(job_id: str, request: Request, db: AsyncSession = Depends(get_db),
                  user: User = Depends(require_verified_user)):
    job = await get_job_for_user(db, job_id, user, request=request)
    return _response(job)


@router.post("/{job_id}/cancel", response_model=JobResponse)
async def cancel_job(job_id: str, request: Request, db: AsyncSession = Depends(get_db),
                     user: User = Depends(require_verified_user)):
    job = await get_job_for_user(db, job_id, user, request=request)
    return _response(await JobService(db).cancel(job))


@router.get("/{job_id}/events")
async def job_events(job_id: str, request: Request, db: AsyncSession = Depends(get_db),
                     user: User = Depends(require_verified_user)):
    await get_job_for_user(db, job_id, user, request=request)

    async def stream():
        last_payload = None
        for _ in range(300):  # 10 minutes at 2s intervals
            if await request.is_disconnected():
                break
            job = await db.get(Job, job_id)
            if job is None:
                yield "event: error\ndata: {\"message\":\"Job not found\"}\n\n"
                break
            payload = _response(job).model_dump(mode="json")
            encoded = json.dumps(payload, default=str)
            if encoded != last_payload:
                yield f"event: status\ndata: {encoded}\n\n"
                last_payload = encoded
            if job.status in TERMINAL:
                yield "event: done\ndata: {}\n\n"
                break
            await asyncio.sleep(2)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})