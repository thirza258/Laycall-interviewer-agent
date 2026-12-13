"""Admin-editable AI routing settings with a process-local cache.

The cache is refreshed at startup and whenever an administrator updates the
setting through this process. Multi-replica deployments should call the reload
endpoint or restart after changing routing.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models.ai import SystemSetting

logger = logging.getLogger(__name__)

KEY = "ai.routing"
_cache: dict = {}


def get_routing() -> dict:
    settings = get_settings()
    base = {
        "task_models": dict(settings.AI_TASK_MODELS),
        "disallowed_models": [],
        "default_model": settings.AI_DEFAULT_MODEL,
        "default_provider": settings.AI_DEFAULT_PROVIDER,
    }
    base.update({k: v for k, v in _cache.items() if v is not None})
    return base


def task_model(task: str | None) -> str | None:
    if not task:
        return None
    return get_routing().get("task_models", {}).get(task)


def is_model_allowed(model: str) -> bool:
    return model not in set(get_routing().get("disallowed_models") or [])


async def load_routing(db: AsyncSession) -> dict:
    global _cache
    row = (await db.execute(select(SystemSetting).where(SystemSetting.key == KEY))).scalar_one_or_none()
    _cache = dict(row.value) if row else {}
    return get_routing()


async def save_routing(db: AsyncSession, value: dict, *, updated_by: str | None = None) -> dict:
    global _cache
    row = (await db.execute(select(SystemSetting).where(SystemSetting.key == KEY))).scalar_one_or_none()
    if row is None:
        row = SystemSetting(key=KEY, value=value, updated_by=updated_by)
        db.add(row)
    else:
        row.value = value
        row.updated_by = updated_by
    await db.commit()
    _cache = dict(value)
    return get_routing()


def clear_cache() -> None:
    global _cache
    _cache = {}