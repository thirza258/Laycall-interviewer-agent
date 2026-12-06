"""Security-sensitive audit trail."""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security.context import request_id_var
from app.db.models.identity import AuditLog

logger = logging.getLogger(__name__)

# Never include resume text, transcripts, tokens or email bodies in metadata.
SENSITIVE_KEYS = {"password", "token", "refresh_token", "access_token", "authorization", "resume_text", "answer"}


def _sanitize(meta: dict[str, Any] | None) -> dict[str, Any]:
    if not meta:
        return {}
    clean: dict[str, Any] = {}
    for key, value in meta.items():
        if key.lower() in SENSITIVE_KEYS:
            clean[key] = "[redacted]"
        elif isinstance(value, str) and len(value) > 500:
            clean[key] = value[:500] + "…"
        else:
            clean[key] = value
    return clean


async def record_audit(
    db: AsyncSession,
    *,
    action: str,
    user_id: str | None = None,
    resource_type: str | None = None,
    resource_id: str | int | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    meta: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        ip_address=ip_address,
        user_agent=(user_agent or "")[:500] or None,
        meta={**_sanitize(meta), "request_id": request_id_var.get()},
    )
    db.add(entry)
    return entry


async def record_audit_detached(**kwargs: Any) -> None:
    """Best-effort audit for paths that raise before the request commits."""
    from app.db.session import AsyncSessionLocal

    try:
        async with AsyncSessionLocal() as db:
            await record_audit(db, **kwargs)
            await db.commit()
    except Exception as exc:  # pragma: no cover - logging must never break the request
        logger.warning("Could not persist audit entry %s: %s", kwargs.get("action"), exc)