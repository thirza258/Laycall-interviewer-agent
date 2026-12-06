"""Notification center and device registration."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.core.security.deps import get_current_user, require_verified_user
from app.db.models.identity import DeviceToken, User
from app.db.models.notification import Notification
from app.db.session import get_db

router = APIRouter(prefix="/api/v1/users/me", tags=["notifications"])


class DeviceTokenCreate(BaseModel):
    token: str = Field(min_length=10, max_length=500)
    platform: str = Field(default="android", pattern="^(android|ios|web)$")


class NotificationPreferencesUpdate(BaseModel):
    interview_reminders: bool | None = None
    learning_reminders: bool | None = None
    evaluation_complete: bool | None = None
    milestones: bool | None = None
    security_alerts: bool | None = None
    lock_screen_detail: bool | None = None


@router.get("/notifications")
async def list_notifications(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                             db: AsyncSession = Depends(get_db),
                             user: User = Depends(get_current_user)):
    total = (await db.execute(
        select(func.count(Notification.id)).where(Notification.user_id == user.id)
    )).scalar_one()
    unread = (await db.execute(
        select(func.count(Notification.id)).where(
            Notification.user_id == user.id, Notification.read_at.is_(None)
        )
    )).scalar_one()
    rows = (await db.execute(
        select(Notification).where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()
    return {
        "items": [
            {
                "id": row.id, "type": row.type, "title": row.title, "body": row.body,
                "data": row.data, "read": row.read_at is not None, "created_at": row.created_at,
            }
            for row in rows
        ],
        "total": total,
        "unread": unread,
        "page": page,
        "page_size": page_size,
    }


@router.post("/notifications/{notification_id}/read")
async def mark_read(notification_id: str, db: AsyncSession = Depends(get_db),
                    user: User = Depends(get_current_user)):
    row = (await db.execute(
        select(Notification).where(
            Notification.id == notification_id, Notification.user_id == user.id
        )
    )).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Notification not found")
    row.read_at = row.read_at or datetime.now(timezone.utc)
    await db.commit()
    return {"id": row.id, "read": True}


@router.post("/notifications/read-all")
async def mark_all_read(db: AsyncSession = Depends(get_db),
                        user: User = Depends(get_current_user)):
    rows = (await db.execute(
        select(Notification).where(
            Notification.user_id == user.id, Notification.read_at.is_(None)
        )
    )).scalars().all()
    now = datetime.now(timezone.utc)
    for row in rows:
        row.read_at = now
    await db.commit()
    return {"updated": len(rows)}


@router.delete("/notifications/{notification_id}", status_code=204)
async def delete_notification(notification_id: str, db: AsyncSession = Depends(get_db),
                              user: User = Depends(get_current_user)):
    row = (await db.execute(
        select(Notification).where(
            Notification.id == notification_id, Notification.user_id == user.id
        )
    )).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Notification not found")
    await db.delete(row)
    await db.commit()


@router.patch("/notification-preferences")
async def update_notification_preferences(payload: NotificationPreferencesUpdate,
                                          db: AsyncSession = Depends(get_db),
                                          user: User = Depends(get_current_user)):
    if user.profile is None:
        from app.db.models.identity import UserProfile
        user.profile = UserProfile(user_id=user.id)
        db.add(user.profile)
    preferences = dict(user.profile.notification_preferences or {})
    preferences.update({key: value for key, value in payload.model_dump(exclude_unset=True).items() if value is not None})
    user.profile.notification_preferences = preferences
    await db.commit()
    return {"notification_preferences": preferences}


@router.post("/device-tokens", status_code=201)
async def register_device(payload: DeviceTokenCreate, db: AsyncSession = Depends(get_db),
                          user: User = Depends(get_current_user)):
    existing = (await db.execute(
        select(DeviceToken).where(DeviceToken.token == payload.token)
    )).scalar_one_or_none()
    if existing is not None and existing.user_id != user.id:
        await db.delete(existing)
        existing = None
    if existing is None:
        existing = DeviceToken(
            id=str(uuid.uuid4()), user_id=user.id, token=payload.token, platform=payload.platform,
        )
        db.add(existing)
    else:
        existing.last_seen_at = datetime.now(timezone.utc)
        existing.platform = payload.platform
    await db.commit()
    return {"id": existing.id, "platform": existing.platform}


@router.delete("/device-tokens/{token_id}", status_code=204)
async def remove_device(token_id: str, db: AsyncSession = Depends(get_db),
                        user: User = Depends(get_current_user)):
    row = (await db.execute(
        select(DeviceToken).where(DeviceToken.id == token_id, DeviceToken.user_id == user.id)
    )).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Device token not found")
    await db.delete(row)
    await db.commit()