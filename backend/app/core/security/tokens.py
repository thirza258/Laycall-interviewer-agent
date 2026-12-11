"""Token creation, hashing and JWT helpers.

Access tokens are short-lived JWTs. Refresh and one-time tokens are opaque
random strings; only their SHA-256 hashes are persisted, so a database leak
does not hand out live credentials.
"""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt

from app.core.config import get_settings


class TokenError(Exception):
    pass


def new_opaque_token(nbytes: int = 48) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_access_token(*, user_id: str, session_id: str, is_admin: bool = False, ttl_minutes: int | None = None) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=ttl_minutes or settings.ACCESS_TOKEN_TTL_MINUTES)
    payload = {
        "sub": user_id,
        "sid": session_id,
        "adm": is_admin,
        "typ": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("Access token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError("Access token is invalid.") from exc
    if payload.get("typ") != "access" or not payload.get("sub") or not payload.get("sid"):
        raise TokenError("Access token is invalid.")
    return payload


def create_state_token(purpose: str, ttl_minutes: int = 10, **claims: Any) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "typ": purpose,
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl_minutes)).timestamp()),
        **claims,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def decode_state_token(token: str, purpose: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    except jwt.InvalidTokenError as exc:
        raise TokenError("Invalid or expired state token.") from exc
    if payload.get("typ") != purpose:
        raise TokenError("Invalid state token.")
    return payload