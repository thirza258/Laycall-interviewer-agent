"""Redis-backed job worker.

Run with: python -m app.workers.worker
"""
from __future__ import annotations

import asyncio
import logging
import signal
import time

from redis.asyncio import from_url
from sqlalchemy import select

from app.core.config import get_settings
from app.db.models.job import Job, JobStatus
from app.db.session import AsyncSessionLocal
from app.services.job_service import JobService

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("worker")

QUEUE = "laycall:jobs"
DELAYED = "laycall:jobs:delayed"
DEAD = "laycall:jobs:dead"

_stop = asyncio.Event()


def _handle_signal(*_args):
    logger.info("Shutdown requested; finishing the current job...")
    _stop.set()


async def process_job(redis, job_id: str) -> None:
    async with AsyncSessionLocal() as db:
        job = (await db.execute(select(Job).where(Job.id == job_id))).scalar_one_or_none()
        if job is None:
            logger.warning("Job %s no longer exists", job_id)
            return
        if job.status == JobStatus.CANCELLED.value:
            logger.info("Skipping cancelled job %s", job_id)
            return
        if job.status in {JobStatus.COMPLETED.value, JobStatus.FAILED.value}:
            return
        await JobService(db).run_now(job)
        if job.status == JobStatus.FAILED.value:
            await redis.lpush(DEAD, job.id)
        elif job.status == JobStatus.RETRYING.value:
            # Requeued by JobService through the delayed queue; nothing else.
            pass


async def promote_delayed(redis) -> None:
    now = time.time()
    due = await redis.zrangebyscore(DELAYED, 0, now, start=0, num=20)
    for job_id in due:
        if await redis.zrem(DELAYED, job_id):
            await redis.lpush(QUEUE, job_id)


async def worker_loop() -> None:
    settings = get_settings()
    if not settings.REDIS_URL:
        raise SystemExit("REDIS_URL is required to run the worker.")
    redis = from_url(settings.REDIS_URL, decode_responses=True)
    logger.info("Worker started; waiting on %s", QUEUE)
    try:
        while not _stop.is_set():
            await promote_delayed(redis)
            item = await redis.brpop([QUEUE], timeout=int(settings.WORKER_POLL_INTERVAL))
            if item is None:
                continue
            _, job_id = item
            try:
                await process_job(redis, job_id)
            except Exception as exc:  # pragma: no cover - top-level safety net
                logger.error("Unhandled worker error for %s: %s", job_id, exc, exc_info=True)
                await redis.lpush(DEAD, job_id)
    finally:
        await redis.aclose()
        logger.info("Worker stopped")


def main() -> None:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _handle_signal)
    loop.run_until_complete(worker_loop())


if __name__ == "__main__":
    main()