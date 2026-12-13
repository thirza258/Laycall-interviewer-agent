"""Authentication and authorization dependencies."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security.context import (
    ai_preference_mode_var,
    ai_preferred_provider_var,
    openrouter_api_key_var,
    set_request_context,
)
from app.core.security.ai_credentials import decrypt_openrouter_key
from app.core.security.tokens import TokenError, decode_access_token
from app.db.models.identity import User, UserSession
from app.db.session import get_db

bearer_scheme = HTTPBearer(auto_error=False)


def client_meta(request: Request) -> tuple[str | None, str | None]:
    forwarded = request.headers.get("x-forwarded-for")
    ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else None)
    return ip, request.headers.get("user-agent")


async def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    try:
        payload = decode_access_token(credentials.credentials)
    except TokenError:
        return None

    session = await db.get(UserSession, payload["sid"])
    now = datetime.now(timezone.utc)
    if session is None or session.user_id != payload["sub"] or session.revoked_at is not None:
        return None
    expires = session.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= now:
        return None
    user = await db.get(User, session.user_id)
    if user is None or not user.is_active:
        return None
    set_request_context(user_id=user.id)
    preferences = (user.profile.ai_preferences if user.profile else {}) or {}
    mode = str(preferences.get("mode") or "balanced").lower()
    if mode in {"cost", "quality", "latency"}:
        ai_preference_mode_var.set(mode)
    provider = preferences.get("preferred_provider")
    if isinstance(provider, str) and provider:
        ai_preferred_provider_var.set(provider)
    encrypted_key = (
        user.profile.openrouter_api_key_encrypted if user.profile else None
    )
    user_key = decrypt_openrouter_key(encrypted_key)
    if user_key:
        openrouter_api_key_var.set(user_key)
    return user


async def get_current_user(user: User | None = Depends(get_optional_user)) -> User:
    if user is None:
        raise UnauthorizedError()
    return user


async def require_verified_user(
    user: User = Depends(get_current_user),
) -> User:
    """Backward-compatible dependency name.

    Email verification is not required to use Laycall. Keeping the dependency
    avoids a noisy rename across every AI endpoint while ensuring no account
    is gated on an out-of-band email step.
    """
    return user


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise ForbiddenError("Administrator access required.")
    return user


async def get_current_session(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> UserSession:
    if credentials is None:
        raise UnauthorizedError()
    try:
        payload = decode_access_token(credentials.credentials)
    except TokenError as exc:
        raise UnauthorizedError(str(exc)) from exc
    session = await db.get(UserSession, payload["sid"])
    if session is None or session.revoked_at is not None:
        raise UnauthorizedError("Session has been revoked.")
    return session