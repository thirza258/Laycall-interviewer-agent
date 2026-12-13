"""In-app notifications and optional Firebase Cloud Messaging delivery."""
from __future__ import annotations

import json
import logging
import time
import uuid
from datetime import datetime, timezone

import httpx
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models.identity import DeviceToken
from app.db.models.notification import Notification

logger = logging.getLogger(__name__)

_token_cache: dict = {"access_token": None, "expires_at": 0.0}


async def notify(
    db: AsyncSession,
    *,
    user_id: str,
    type: str,
    title: str,
    body: str,
    data: dict | None = None,
    sensitive: bool = False,
) -> Notification:
    notification = Notification(
        id=str(uuid.uuid4()),
        user_id=user_id,
        type=type,
        title=title[:200],
        body=body,
        data=data or {},
        sensitive=sensitive,
    )
    db.add(notification)
    try:
        await db.flush()
    except Exception as exc:  # notifications must not break the main operation
        logger.warning("Could not create notification: %s", exc)
    return notification


async def dispatch_push(db: AsyncSession, notification: Notification) -> bool:
    settings = get_settings()
    if not settings.PUSH_NOTIFICATIONS_ENABLED:
        return False
    tokens = (await db.execute(
        select(DeviceToken).where(DeviceToken.user_id == notification.user_id)
    )).scalars().all()
    if not tokens:
        return False
    access_token = await _fcm_access_token()
    if access_token is None:
        return False

    # Lock-screen text never includes sensitive detail.
    push_title = notification.title
    push_body = "Open Laycall to view details." if notification.sensitive else notification.body[:200]
    push_data = {"type": notification.type, "notification_id": notification.id}
    if not notification.sensitive:
        push_data.update({key: str(value) for key, value in notification.data.items()})
    delivered = False
    async with httpx.AsyncClient(timeout=10.0) as client:
        for device in tokens:
            response = await client.post(
                f"https://fcm.googleapis.com/v1/projects/{settings.FCM_PROJECT_ID}/messages:send",
                headers={"Authorization": f"Bearer {access_token}"},
                json={"message": {
                    "token": device.token,
                    "notification": {"title": push_title, "body": push_body},
                    "data": push_data,
                }},
            )
            if response.status_code == 200:
                delivered = True
            elif response.status_code in {404, 400}:
                logger.info("Removing rejected FCM token for user %s", device.user_id)
                await db.delete(device)
    if delivered:
        notification.pushed_at = datetime.now(timezone.utc)
    await db.commit()
    return delivered


async def _fcm_access_token() -> str | None:
    settings = get_settings()
    if not settings.FCM_CREDENTIALS_JSON or not settings.FCM_PROJECT_ID:
        return None
    if _token_cache["access_token"] and _token_cache["expires_at"] > time.time() + 60:
        return _token_cache["access_token"]
    try:
        credentials = json.loads(settings.FCM_CREDENTIALS_JSON)
        now = int(time.time())
        assertion = jwt.encode(
            {
                "iss": credentials["client_email"],
                "scope": "https://www.googleapis.com/auth/firebase.messaging",
                "aud": credentials.get("token_uri", "https://oauth2.googleapis.com/token"),
                "iat": now,
                "exp": now + 3600,
            },
            credentials["private_key"],
            algorithm="RS256",
        )
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                credentials.get("token_uri", "https://oauth2.googleapis.com/token"),
                data={
                    "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                    "assertion": assertion,
                },
            )
        if response.status_code != 200:
            logger.warning("FCM token exchange failed: %s", response.status_code)
            return None
        payload = response.json()
        _token_cache["access_token"] = payload["access_token"]
        _token_cache["expires_at"] = time.time() + int(payload.get("expires_in", 3600))
        return payload["access_token"]
    except Exception as exc:
        logger.warning("Could not obtain an FCM access token: %s", exc)
        return None