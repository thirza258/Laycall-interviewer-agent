"""Authentication domain service."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, ConflictError, UnauthorizedError, ValidationAppError
from app.core.security.email import EmailService
from app.core.security.passwords import (
    PasswordPolicyError,
    hash_password,
    validate_password_strength,
    verify_password,
)
from app.core.security.tokens import (
    create_access_token,
    hash_token,
    new_opaque_token,
)
from app.db.models.identity import (
    OneTimeToken,
    User,
    UserProfile,
    UserSession,
)
from app.db.models.resume import Resume

logger = logging.getLogger(__name__)


def aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def normalize_email(email: str) -> str:
    return email.strip().casefold()


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.settings = get_settings()
        self.email = EmailService()

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------
    async def register(self, *, email: str, password: str, display_name: str) -> User:
        email = normalize_email(email)
        display_name = display_name.strip()
        try:
            validate_password_strength(password, email=email, name=display_name)
        except PasswordPolicyError as exc:
            raise ValidationAppError(str(exc)) from exc

        existing = (await self.db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if existing is not None:
            raise ConflictError("An account with this email already exists.", code="EMAIL_ALREADY_REGISTERED")

        auto_verify = (
            self.settings.IS_DEVELOPMENT and self.settings.AUTO_VERIFY_EMAIL_IN_DEVELOPMENT
        )
        user = User(
            email=email,
            password_hash=hash_password(password),
            display_name=display_name,
            email_verified_at=datetime.now(timezone.utc) if auto_verify else None,
        )
        user.profile = UserProfile()
        self.db.add(user)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise ConflictError("An account with this email already exists.", code="EMAIL_ALREADY_REGISTERED") from exc

        if not auto_verify:
            await self.issue_email_verification(user)
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def issue_email_verification(self, user: User, *, email: str | None = None) -> str | None:
        target = normalize_email(email or user.email)
        if not self.settings.IS_DEVELOPMENT or not self.settings.AUTO_VERIFY_EMAIL_IN_DEVELOPMENT:
            token = await self._issue_one_time(
                user.id,
                purpose="email_verify",
                ttl=timedelta(hours=self.settings.EMAIL_VERIFICATION_TTL_HOURS),
                meta={"email": target},
            )
            await self.email.send_verification(target, token, user.display_name)
            return token
        return None

    async def verify_email(self, raw_token: str) -> User:
        entry = await self._consume_one_time(raw_token, purpose="email_verify")
        user = await self.db.get(User, entry.user_id)
        if user is None:
            raise UnauthorizedError("This verification link is no longer valid.")
        user.email_verified_at = datetime.now(timezone.utc)
        await self.db.commit()
        return user

    async def resend_verification(self, user: User) -> None:
        if user.email_verified_at is not None:
            raise ConflictError("This email address is already verified.", code="ALREADY_VERIFIED")
        await self.issue_email_verification(user)

    # ------------------------------------------------------------------
    # Login / sessions
    # ------------------------------------------------------------------
    async def authenticate(self, email: str, password: str) -> User:
        email = normalize_email(email)
        user = (await self.db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if user is None or not user.is_active or not verify_password(user.password_hash, password):
            raise UnauthorizedError("Invalid email or password.")
        return user

    async def start_session(
        self,
        user: User,
        *,
        user_agent: str | None = None,
        ip_address: str | None = None,
        family_id: str | None = None,
    ) -> tuple[UserSession, str, str]:
        import uuid

        raw = new_opaque_token()
        session = UserSession(
            id=str(uuid.uuid4()),
            user_id=user.id,
            token_hash=hash_token(raw),
            family_id=family_id or str(uuid.uuid4()),
            user_agent=(user_agent or "")[:500] or None,
            ip_address=ip_address,
            expires_at=datetime.now(timezone.utc) + timedelta(days=self.settings.REFRESH_TOKEN_TTL_DAYS),
        )
        self.db.add(session)
        await self.db.flush()
        access = create_access_token(user_id=user.id, session_id=session.id, is_admin=user.is_admin)
        await self.db.commit()
        return session, access, raw

    async def rotate_refresh(self, raw_token: str, *, user_agent: str | None = None,
                             ip_address: str | None = None) -> tuple[User, UserSession, str, str]:
        session = (await self.db.execute(
            select(UserSession).where(UserSession.token_hash == hash_token(raw_token))
        )).scalar_one_or_none()
        now = datetime.now(timezone.utc)
        if session is None:
            raise UnauthorizedError("Invalid refresh token.")
        if session.revoked_at is not None:
            # A revoked token being replayed means the token likely leaked.
            # Kill the whole rotation family, not just this row.
            await self.db.execute(
                update(UserSession)
                .where(UserSession.family_id == session.family_id, UserSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            await self.db.commit()
            logger.warning("Refresh token reuse detected for user %s", session.user_id)
            raise UnauthorizedError("This session is no longer valid. Please sign in again.")
        if aware(session.expires_at) <= now:
            raise UnauthorizedError("Your session has expired. Please sign in again.")
        user = await self.db.get(User, session.user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("This account is not available.")

        session.revoked_at = now
        session.last_used_at = now
        new_session, access, new_raw = await self.start_session(
            user,
            user_agent=user_agent,
            ip_address=ip_address,
            family_id=session.family_id,
        )
        return user, new_session, access, new_raw

    async def revoke_session(self, user: User, session_id: str) -> bool:
        session = await self.db.get(UserSession, session_id)
        if session is None or session.user_id != user.id:
            return False
        if session.revoked_at is None:
            session.revoked_at = datetime.now(timezone.utc)
            await self.db.commit()
        return True

    async def revoke_refresh_token(self, raw_token: str) -> None:
        session = (await self.db.execute(
            select(UserSession).where(UserSession.token_hash == hash_token(raw_token))
        )).scalar_one_or_none()
        if session is not None and session.revoked_at is None:
            session.revoked_at = datetime.now(timezone.utc)
            await self.db.commit()

    async def revoke_all_sessions(self, user_id: str, *, except_session_id: str | None = None) -> int:
        stmt = update(UserSession).where(
            UserSession.user_id == user_id, UserSession.revoked_at.is_(None)
        )
        if except_session_id:
            stmt = stmt.where(UserSession.id != except_session_id)
        result = await self.db.execute(stmt.values(revoked_at=datetime.now(timezone.utc)))
        await self.db.commit()
        return result.rowcount or 0

    # ------------------------------------------------------------------
    # Password reset
    # ------------------------------------------------------------------
    async def request_password_reset(self, email: str) -> None:
        email = normalize_email(email)
        user = (await self.db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if user is None or not user.is_active:
            # Same response either way; never reveal whether the account exists.
            return
        token = await self._issue_one_time(
            user.id,
            purpose="password_reset",
            ttl=timedelta(minutes=self.settings.PASSWORD_RESET_TTL_MINUTES),
        )
        await self.db.commit()
        await self.email.send_password_reset(user.email, token, user.display_name)

    async def reset_password(self, raw_token: str, new_password: str) -> User:
        entry = await self._consume_one_time(raw_token, purpose="password_reset")
        user = await self.db.get(User, entry.user_id)
        if user is None:
            raise UnauthorizedError("This reset link is no longer valid.")
        try:
            validate_password_strength(new_password, email=user.email, name=user.display_name)
        except PasswordPolicyError as exc:
            raise ValidationAppError(str(exc)) from exc
        user.password_hash = hash_password(new_password)
        await self.db.execute(
            update(UserSession)
            .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
            .values(revoked_at=datetime.now(timezone.utc))
        )
        await self.db.commit()
        await self.email.send_security_alert(
            user.email, user.display_name, "Your password was changed and all sessions were signed out."
        )
        return user

    async def change_password(self, user: User, current_password: str, new_password: str) -> None:
        if not verify_password(user.password_hash, current_password):
            raise UnauthorizedError("Current password is incorrect.")
        try:
            validate_password_strength(new_password, email=user.email, name=user.display_name)
        except PasswordPolicyError as exc:
            raise ValidationAppError(str(exc)) from exc
        user.password_hash = hash_password(new_password)
        await self.revoke_all_sessions(user.id)
        await self.email.send_security_alert(
            user.email, user.display_name, "Your password was changed and all sessions were signed out."
        )

    async def request_email_change(self, user: User, new_email: str, password: str) -> None:
        if not verify_password(user.password_hash, password):
            raise UnauthorizedError("Password is incorrect.")
        new_email = normalize_email(new_email)
        if new_email == user.email:
            raise ConflictError("That is already your email address.")
        existing = (await self.db.execute(select(User).where(User.email == new_email))).scalar_one_or_none()
        if existing is not None:
            raise ConflictError("An account with this email already exists.", code="EMAIL_ALREADY_REGISTERED")
        token = await self._issue_one_time(
            user.id,
            purpose="email_change",
            ttl=timedelta(hours=self.settings.EMAIL_VERIFICATION_TTL_HOURS),
            meta={"email": new_email},
        )
        await self.db.commit()
        if self.settings.IS_DEVELOPMENT and self.settings.AUTO_VERIFY_EMAIL_IN_DEVELOPMENT:
            user.email = new_email
            user.email_verified_at = datetime.now(timezone.utc)
            await self.db.commit()
        else:
            await self.email.send_verification(new_email, token, user.display_name)

    async def confirm_email_change(self, raw_token: str) -> User:
        entry = await self._consume_one_time(raw_token, purpose="email_change")
        user = await self.db.get(User, entry.user_id)
        if user is None:
            raise UnauthorizedError("This verification link is no longer valid.")
        new_email = normalize_email(entry.meta.get("email", ""))
        if not new_email:
            raise UnauthorizedError("This verification link is no longer valid.")
        user.email = new_email
        user.email_verified_at = datetime.now(timezone.utc)
        await self.db.commit()
        return user

    # ------------------------------------------------------------------
    # Account management
    # ------------------------------------------------------------------
    async def delete_account(self, user: User, password: str) -> None:
        if user.password_hash and not verify_password(user.password_hash, password):
            raise UnauthorizedError("Password is incorrect.")

        from app.db.models.advanced import VoiceSession
        from app.db.models.ai import LLMTrace
        from app.db.models.billing import UsageEvent

        resumes = (await self.db.execute(
            select(Resume).where(Resume.user_id == user.id)
        )).scalars().all()
        voice_sessions = (await self.db.execute(
            select(VoiceSession).where(VoiceSession.user_id == user.id)
        )).scalars().all()
        resume_objects = {row.file_path for row in resumes if row.file_path}
        audio_objects = {
            row.audio_object for row in voice_sessions if row.audio_object
        }

        # Usage events and AI traces have no cascading FK because they are
        # operational records; remove the user's copies explicitly.
        await self.db.execute(delete(UsageEvent).where(UsageEvent.user_id == user.id))
        await self.db.execute(delete(LLMTrace).where(LLMTrace.user_id == user.id))
        await self.db.delete(user)
        await self.db.commit()

        from app.core.minio_client import MinIOClient

        for object_name in resume_objects | audio_objects:
            try:
                MinIOClient.delete_object(object_name)
            except Exception as exc:  # best effort after the account is gone
                logger.warning("Could not delete private object %s during account deletion: %s",
                               object_name, exc)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    async def _issue_one_time(
        self,
        user_id: str,
        *,
        purpose: str,
        ttl: timedelta,
        meta: dict | None = None,
    ) -> str:
        import uuid

        raw = new_opaque_token()
        self.db.add(OneTimeToken(
            id=str(uuid.uuid4()),
            user_id=user_id,
            token_hash=hash_token(raw),
            purpose=purpose,
            meta=meta or {},
            expires_at=datetime.now(timezone.utc) + ttl,
        ))
        await self.db.flush()
        return raw

    async def _consume_one_time(self, raw_token: str, *, purpose: str) -> OneTimeToken:
        entry = (await self.db.execute(
            select(OneTimeToken).where(
                OneTimeToken.token_hash == hash_token(raw_token),
                OneTimeToken.purpose == purpose,
            )
        )).scalar_one_or_none()
        now = datetime.now(timezone.utc)
        if entry is None or entry.used_at is not None or aware(entry.expires_at) <= now:
            raise UnauthorizedError("This link is invalid or has expired.")
        entry.used_at = now
        await self.db.flush()
        return entry