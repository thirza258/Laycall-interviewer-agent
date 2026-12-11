"""Usage metering shared by AI, storage, voice and coding services."""
from __future__ import annotations

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.billing import UsageEvent

logger = logging.getLogger(__name__)


async def record_usage(
    db: AsyncSession,
    *,
    user_id: str | None,
    kind: str,
    quantity: float = 1.0,
    cost_usd: float = 0.0,
    organization_id: str | None = None,
    meta: dict | None = None,
    commit: bool = True,
) -> None:
    db.add(UsageEvent(
        id=str(uuid.uuid4()),
        user_id=user_id,
        organization_id=organization_id,
        kind=kind,
        quantity=quantity,
        cost_usd=cost_usd,
        meta=meta or {},
    ))
    if not commit:
        return
    try:
        await db.commit()
    except Exception as exc:  # pragma: no cover - metering must not break the feature
        logger.warning("Could not record usage event %s: %s", kind, exc)
        await db.rollback()