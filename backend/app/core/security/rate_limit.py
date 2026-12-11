"""Login and API rate limiting.

The in-process store is correct for one API process; when REDIS_URL is set,
counters are shared across replicas. Failure to reach Redis degrades to the
in-process limiter instead of failing open.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict, deque

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class InMemoryRateLimiter:
    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def hit(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        async with self._lock:
            bucket = self._events[key]
            cutoff = now - window_seconds
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(window_seconds - (now - bucket[0])))
                return False, retry_after
            bucket.append(now)
            if len(self._events) > 10_000:
                self._prune(now, window_seconds)
            return True, 0

    def _prune(self, now: float, window_seconds: int) -> None:
        cutoff = now - window_seconds
        for key in list(self._events):
            bucket = self._events[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if not bucket:
                del self._events[key]

    async def reset(self, key: str) -> None:
        async with self._lock:
            self._events.pop(key, None)

    async def clear(self) -> None:
        async with self._lock:
            self._events.clear()


class RedisRateLimiter:
    def __init__(self, url: str) -> None:
        from redis.asyncio import from_url

        self._redis = from_url(url, decode_responses=True)

    async def hit(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        redis_key = f"ratelimit:{key}"
        try:
            count = await self._redis.incr(redis_key)
            if count == 1:
                await self._redis.expire(redis_key, window_seconds)
            if count > limit:
                ttl = await self._redis.ttl(redis_key)
                return False, max(1, int(ttl))
            return True, 0
        except Exception as exc:  # pragma: no cover - depends on Redis availability
            logger.warning("Redis rate limiter unavailable, using in-process fallback: %s", exc)
            return await _fallback.hit(key, limit, window_seconds)

    async def reset(self, key: str) -> None:
        try:
            await self._redis.delete(f"ratelimit:{key}")
        except Exception:
            await _fallback.reset(key)

    async def clear(self) -> None:
        try:
            async for key in self._redis.scan_iter("ratelimit:*"):
                await self._redis.delete(key)
        except Exception:
            await _fallback.clear()


_fallback = InMemoryRateLimiter()


def get_rate_limiter():
    url = get_settings().REDIS_URL
    if url:
        try:
            return RedisRateLimiter(url)
        except Exception as exc:  # pragma: no cover
            logger.warning("Could not initialise Redis rate limiter: %s", exc)
    return _fallback


rate_limiter = get_rate_limiter()