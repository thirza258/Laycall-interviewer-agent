"""Authentication endpoints: register, login, refresh, reset, OAuth."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, ConflictError, UnauthorizedError, ValidationAppError
from app.core.security.audit import record_audit
from app.core.security.deps import client_meta, get_optional_user
from app.core.security.email import EmailService
from app.core.security.rate_limit import rate_limiter
from app.core.security.tokens import (
    TokenError,
    create_state_token,
    decode_state_token,
    hash_token,
    new_opaque_token,
)
from app.db.models.identity import OAuthAccount, OneTimeToken, User
from app.db.session import get_db
from app.domains.identity.auth_service import AuthService, normalize_email
from app.schemas.auth import (
    EmailChangeRequest,
    LoginRequest,
    MessageResponse,
    OAuthExchangeRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
    VerifyEmailRequest,
)
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
logger = logging.getLogger(__name__)


class OAuthStartResponse(BaseModel):
    authorization_url: str


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.COOKIE_SECURE_EFFECTIVE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=settings.REFRESH_TOKEN_TTL_DAYS * 24 * 3600,
        path="/api/v1/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path="/api/v1/auth",
        secure=settings.COOKIE_SECURE_EFFECTIVE,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
    )


def _is_native(request: Request) -> bool:
    return (request.headers.get("x-client") or "").lower() in {"native", "android", "ios", "mobile"}


def _origin_allowed(request: Request) -> bool:
    origin = request.headers.get("origin")
    if not origin:
        return True
    settings = get_settings()
    return origin in settings.ALLOWED_ORIGINS


def _token_response(user: User, access: str, raw_refresh: str | None, *, expires_in: int | None = None) -> TokenResponse:
    settings = get_settings()
    return TokenResponse(
        access_token=access,
        expires_in=expires_in or settings.ACCESS_TOKEN_TTL_MINUTES * 60,
        refresh_token=raw_refresh,
        user=UserResponse.model_validate(user),
    )


def _client_key(request: Request, email: str | None = None) -> list[str]:
    ip, _ = client_meta(request)
    keys = [f"login:ip:{ip or 'unknown'}"]
    if email:
        keys.append(f"login:email:{normalize_email(email)}")
    return keys


@router.get("/config")
async def auth_config() -> dict:
    settings = get_settings()
    return {
        "google_oauth_enabled": settings.OAUTH_GOOGLE_ENABLED,
        "email_verification_required": settings.EMAIL_VERIFICATION_REQUIRED_EFFECTIVE,
        "password_min_length": 10,
        "app_name": settings.APP_NAME,
    }


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, request: Request, response: Response,
                   db: AsyncSession = Depends(get_db)):
    ip, ua = client_meta(request)
    allowed, retry_after = await rate_limiter.hit(f"register:ip:{ip or 'unknown'}", 20, 3600)
    if not allowed:
        raise AppError(429, "RATE_LIMITED", "Too many registration attempts. Please try again later.",
                       headers={"Retry-After": str(retry_after)})

    service = AuthService(db)
    user = await service.register(
        email=str(payload.email), password=payload.password, display_name=payload.display_name
    )
    session, access, raw_refresh = await service.start_session(user, user_agent=ua, ip_address=ip)
    await record_audit(db, action="auth.register", user_id=user.id, ip_address=ip, user_agent=ua)
    await db.commit()

    _set_refresh_cookie(response, raw_refresh)
    return _token_response(user, access, raw_refresh if _is_native(request) else None)


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, request: Request, response: Response,
                db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    ip, ua = client_meta(request)
    keys = _client_key(request, str(payload.email))
    for key in keys:
        allowed, retry_after = await rate_limiter.hit(
            key, settings.LOGIN_RATE_LIMIT_ATTEMPTS, settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS
        )
        if not allowed:
            await record_audit(db, action="auth.login.rate_limited", ip_address=ip, user_agent=ua,
                               meta={"email_domain": str(payload.email).split("@")[-1]})
            await db.commit()
            raise AppError(429, "RATE_LIMITED", "Too many login attempts. Please wait and try again.",
                           headers={"Retry-After": str(retry_after)})

    service = AuthService(db)
    try:
        user = await service.authenticate(str(payload.email), payload.password)
    except UnauthorizedError:
        await record_audit(db, action="auth.login.failed", ip_address=ip, user_agent=ua,
                           meta={"email_domain": str(payload.email).split("@")[-1]})
        await db.commit()
        raise

    for key in keys:
        await rate_limiter.reset(key)
    session, access, raw_refresh = await service.start_session(user, user_agent=ua, ip_address=ip)
    await record_audit(db, action="auth.login.success", user_id=user.id, ip_address=ip, user_agent=ua)
    await db.commit()

    _set_refresh_cookie(response, raw_refresh)
    return _token_response(user, access, raw_refresh if _is_native(request) else None)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(request: Request, response: Response, payload: RefreshRequest | None = None,
                  db: AsyncSession = Depends(get_db)):
    if not _origin_allowed(request):
        raise AppError(403, "CSRF_REJECTED", "Request origin is not allowed.")
    settings = get_settings()
    raw = payload.refresh_token if payload else None
    from_cookie = raw is None
    if raw is None:
        raw = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if not raw:
        raise UnauthorizedError("Refresh token is missing.")

    ip, ua = client_meta(request)
    service = AuthService(db)
    try:
        user, session, access, new_raw = await service.rotate_refresh(
            raw, user_agent=ua, ip_address=ip
        )
    except UnauthorizedError as exc:
        await db.commit()
        _clear_refresh_cookie(response)
        await record_audit(db, action="auth.refresh.failed", ip_address=ip, user_agent=ua)
        await db.commit()
        raise exc

    await record_audit(db, action="auth.refresh", user_id=user.id, ip_address=ip, user_agent=ua)
    await db.commit()
    _set_refresh_cookie(response, new_raw)
    return _token_response(user, access, new_raw if (_is_native(request) or not from_cookie) else None)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response, payload: RefreshRequest | None = None,
                 user: User | None = Depends(get_optional_user), db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    service = AuthService(db)
    raw = payload.refresh_token if payload else None
    raw = raw or request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if raw:
        await service.revoke_refresh_token(raw)
    if user is not None:
        # Revoke the current access session too.
        from app.core.security.tokens import decode_access_token
        authorization = request.headers.get("authorization", "")
        if authorization.lower().startswith("bearer "):
            try:
                payload_token = decode_access_token(authorization.split(" ", 1)[1])
                await service.revoke_session(user, payload_token["sid"])
            except TokenError:
                pass
        ip, ua = client_meta(request)
        await record_audit(db, action="auth.logout", user_id=user.id, ip_address=ip, user_agent=ua)
        await db.commit()
    _clear_refresh_cookie(response)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(payload: VerifyEmailRequest, db: AsyncSession = Depends(get_db)):
    user = await AuthService(db).verify_email(payload.token)
    await record_audit(db, action="auth.email.verified", user_id=user.id)
    await db.commit()
    return MessageResponse(message="Email verified. You can now use all features.")


@router.post("/resend-verification", response_model=MessageResponse)
async def resend_verification(user: User = Depends(get_optional_user),
                              db: AsyncSession = Depends(get_db)):
    if user is None:
        raise UnauthorizedError()
    await AuthService(db).resend_verification(user)
    return MessageResponse(message="If your address needs verification, a new link has been sent.")


@router.post("/password-reset/request", response_model=MessageResponse, status_code=202)
async def request_password_reset(payload: PasswordResetRequest, request: Request,
                                 db: AsyncSession = Depends(get_db)):
    ip, _ = client_meta(request)
    allowed, retry_after = await rate_limiter.hit(f"reset:ip:{ip or 'unknown'}", 10, 3600)
    if not allowed:
        raise AppError(429, "RATE_LIMITED", "Too many reset requests. Please try again later.",
                       headers={"Retry-After": str(retry_after)})
    await AuthService(db).request_password_reset(str(payload.email))
    return MessageResponse(message="If an account exists for that email, a reset link has been sent.")


@router.post("/password-reset/confirm", response_model=MessageResponse)
async def confirm_password_reset(payload: PasswordResetConfirm, request: Request,
                                 db: AsyncSession = Depends(get_db)):
    user = await AuthService(db).reset_password(payload.token, payload.new_password)
    ip, ua = client_meta(request)
    await record_audit(db, action="auth.password.reset", user_id=user.id, ip_address=ip, user_agent=ua)
    await db.commit()
    return MessageResponse(message="Password changed. Sign in with your new password.")


@router.post("/change-email", response_model=MessageResponse)
async def change_email(payload: EmailChangeRequest, user: User = Depends(get_optional_user),
                       db: AsyncSession = Depends(get_db)):
    if user is None:
        raise UnauthorizedError()
    await AuthService(db).request_email_change(user, str(payload.new_email), payload.password)
    await record_audit(db, action="auth.email.change_requested", user_id=user.id)
    await db.commit()
    return MessageResponse(message="Check the new address to confirm the change.")


@router.post("/confirm-email-change", response_model=MessageResponse)
async def confirm_email_change(payload: VerifyEmailRequest, db: AsyncSession = Depends(get_db)):
    user = await AuthService(db).confirm_email_change(payload.token)
    await record_audit(db, action="auth.email.changed", user_id=user.id)
    await db.commit()
    return MessageResponse(message="Email address updated.")


# ----------------------------------------------------------------------
# Google OAuth (optional)
# ----------------------------------------------------------------------
@router.get("/oauth/google/start", response_model=OAuthStartResponse)
async def google_start(request: Request):
    settings = get_settings()
    if not settings.OAUTH_GOOGLE_ENABLED:
        raise AppError(503, "OAUTH_NOT_CONFIGURED", "Google sign-in is not configured on this server.")
    state = create_state_token("oauth_state", ttl_minutes=10, nonce=uuid.uuid4().hex)
    redirect_uri = settings.GOOGLE_REDIRECT_URI or f"{settings.APP_PUBLIC_URL.rstrip('/')}/api/v1/auth/oauth/google/callback"
    query = urlencode({
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "offline",
        "prompt": "consent",
    })
    return OAuthStartResponse(
        authorization_url=f"https://accounts.google.com/o/oauth2/v2/auth?{query}"
    )


@router.get("/oauth/google/callback")
async def google_callback(request: Request, code: str | None = None, state: str | None = None,
                          db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    if not settings.OAUTH_GOOGLE_ENABLED:
        raise AppError(503, "OAUTH_NOT_CONFIGURED", "Google sign-in is not configured on this server.")
    if not code or not state:
        raise ValidationAppError("The Google sign-in response is incomplete.")
    try:
        decode_state_token(state, "oauth_state")
    except TokenError as exc:
        raise AppError(400, "OAUTH_STATE_INVALID", "Sign-in state is invalid or expired.") from exc

    redirect_uri = settings.GOOGLE_REDIRECT_URI or f"{settings.APP_PUBLIC_URL.rstrip('/')}/api/v1/auth/oauth/google/callback"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            token_response = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            if token_response.status_code != 200:
                raise AppError(400, "OAUTH_EXCHANGE_FAILED", "Google sign-in could not be completed.")
            tokens = token_response.json()
            userinfo_response = await client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": f"Bearer {tokens['access_token']}"},
            )
            if userinfo_response.status_code != 200:
                raise AppError(502, "OAUTH_UPSTREAM_ERROR", "Google profile could not be loaded.")
            info = userinfo_response.json()
    except httpx.HTTPError as exc:
        raise AppError(502, "OAUTH_UPSTREAM_ERROR", "Google sign-in is temporarily unavailable.") from exc

    email = normalize_email(info.get("email", ""))
    if not email or not info.get("email_verified", False):
        raise AppError(400, "OAUTH_EMAIL_UNVERIFIED", "Google did not provide a verified email address.")

    account = (await db.execute(
        select(OAuthAccount).where(
            OAuthAccount.provider == "google",
            OAuthAccount.provider_account_id == str(info["sub"]),
        )
    )).scalar_one_or_none()
    if account is not None:
        user = await db.get(User, account.user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("This account is not available.")
    else:
        user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if user is None:
            user = User(
                email=email,
                password_hash=None,
                display_name=(info.get("name") or email.split("@")[0])[:120],
                email_verified_at=datetime.now(timezone.utc),
            )
            from app.db.models.identity import UserProfile
            user.profile = UserProfile()
            db.add(user)
            await db.flush()
        elif user.email_verified_at is None:
            user.email_verified_at = datetime.now(timezone.utc)
        db.add(OAuthAccount(
            user_id=user.id,
            provider="google",
            provider_account_id=str(info["sub"]),
            email=email,
        ))
        await db.commit()

    # Single-use exchange code, so the access token never travels in a URL.
    raw_code = new_opaque_token()
    db.add(OneTimeToken(
        id=str(uuid.uuid4()),
        user_id=user.id,
        token_hash=hash_token(raw_code),
        purpose="oauth_exchange",
        meta={},
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=2),
    ))
    await db.commit()
    await record_audit(db, action="auth.oauth.google", user_id=user.id)
    await db.commit()
    return RedirectResponse(
        f"{settings.APP_PUBLIC_URL.rstrip('/')}/app/#/auth/callback?code={raw_code}",
        status_code=302,
    )


@router.post("/oauth/exchange", response_model=TokenResponse)
async def oauth_exchange(payload: OAuthExchangeRequest, request: Request, response: Response,
                         db: AsyncSession = Depends(get_db)):
    entry = (await db.execute(
        select(OneTimeToken).where(
            OneTimeToken.token_hash == hash_token(payload.code),
            OneTimeToken.purpose == "oauth_exchange",
        )
    )).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    expires = entry.expires_at if entry is not None else None
    if expires is not None and expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if entry is None or entry.used_at is not None or (expires and expires <= now):
        raise UnauthorizedError("This sign-in code is invalid or expired.")
    entry.used_at = now
    user = await db.get(User, entry.user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("This account is not available.")
    ip, ua = client_meta(request)
    service = AuthService(db)
    session, access, raw_refresh = await service.start_session(user, user_agent=ua, ip_address=ip)
    await db.commit()
    _set_refresh_cookie(response, raw_refresh)
    return _token_response(user, access, raw_refresh)


@router.delete("/oauth/google", response_model=MessageResponse)
async def disconnect_google(user: User = Depends(get_optional_user), db: AsyncSession = Depends(get_db)):
    if user is None:
        raise UnauthorizedError()
    accounts = (await db.execute(
        select(OAuthAccount).where(OAuthAccount.user_id == user.id, OAuthAccount.provider == "google")
    )).scalars().all()
    if not accounts:
        raise AppError(404, "OAUTH_NOT_CONNECTED", "No Google account is connected.")
    if user.password_hash is None and len(accounts) == 1:
        raise ConflictError("Set a password before disconnecting your only sign-in method.")
    for account in accounts:
        await db.delete(account)
    await record_audit(db, action="auth.oauth.disconnected", user_id=user.id)
    await db.commit()
    return MessageResponse(message="Google account disconnected.")