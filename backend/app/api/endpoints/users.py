"""Current-user profile, sessions and account management."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError, UnauthorizedError
from app.core.security.audit import record_audit
from app.core.security.deps import get_current_user
from app.core.security.passwords import PasswordPolicyError, hash_password, validate_password_strength, verify_password
from app.core.security.rate_limit import rate_limiter
from app.db.models.identity import User, UserProfile, UserSession
from app.db.models.interview import Interview
from app.db.models.resume import Resume
from app.db.session import get_db
from app.domains.identity.auth_service import AuthService
from app.schemas.auth import (
    DeleteAccountRequest,
    MessageResponse,
    PasswordChangeRequest,
    ProfileResponse,
    ProfileUpdate,
    SessionResponse,
    UserResponse,
)

router = APIRouter(prefix="/api/v1/users", tags=["users"])
logger = logging.getLogger(__name__)


@router.get("/me", response_model=UserResponse)
async def get_me(user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(user)


@router.patch("/me", response_model=UserResponse)
async def update_me(payload: ProfileUpdate, user: User = Depends(get_current_user),
                    db: AsyncSession = Depends(get_db)) -> UserResponse:
    data = payload.model_dump(exclude_unset=True, exclude_none=True)
    display_name = data.pop("display_name", None)
    if display_name:
        user.display_name = display_name
    if user.profile is None:
        user.profile = UserProfile(user_id=user.id)
        db.add(user.profile)

    for field, value in data.items():
        if field in {"notification_preferences", "ai_preferences"}:
            current = dict(getattr(user.profile, field) or {})
            current.update(value)
            setattr(user.profile, field, current)
        else:
            setattr(user.profile, field, value)

    await record_audit(db, action="user.profile.updated", user_id=user.id,
                       meta={"fields": sorted(data)})
    await db.commit()
    await db.refresh(user)
    return UserResponse.model_validate(user)


@router.post("/me/password", response_model=MessageResponse)
async def change_password(payload: PasswordChangeRequest, user: User = Depends(get_current_user),
                          db: AsyncSession = Depends(get_db)):
    await AuthService(db).change_password(user, payload.current_password, payload.new_password)
    await record_audit(db, action="user.password.changed", user_id=user.id)
    await db.commit()
    return MessageResponse(message="Password changed. Sign in again on your other devices.")


@router.get("/me/sessions", response_model=list[SessionResponse])
async def list_sessions(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    sessions = (await db.execute(
        select(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .order_by(UserSession.created_at.desc())
        .limit(100)
    )).scalars().all()
    response = []
    for session in sessions:
        expires = session.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires <= now:
            continue
        item = SessionResponse.model_validate(session)
        response.append(item)
    return response


@router.delete("/me/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session(session_id: str, user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)):
    revoked = await AuthService(db).revoke_session(user, session_id)
    if not revoked:
        raise NotFoundError("Session not found")
    await record_audit(db, action="user.session.revoked", user_id=user.id, resource_type="session",
                       resource_id=session_id)
    await db.commit()


@router.post("/me/sessions/revoke-all", response_model=MessageResponse)
async def revoke_all_sessions(user: User = Depends(get_current_user),
                              db: AsyncSession = Depends(get_db)):
    count = await AuthService(db).revoke_all_sessions(user.id)
    await record_audit(db, action="user.sessions.revoked_all", user_id=user.id, meta={"count": count})
    await db.commit()
    return MessageResponse(message="All sessions have been signed out.")


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(payload: DeleteAccountRequest, user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)):
    if user.password_hash:
        if not verify_password(user.password_hash, payload.password):
            raise UnauthorizedError("Password is incorrect.")
    await record_audit(db, action="user.account.deleted", user_id=user.id)
    # Audit rows survive via ON DELETE SET NULL; business data cascades.
    user_id = user.id
    await AuthService(db).delete_account(user, payload.password)
    logger.info("Account deleted: %s", user_id)


@router.get("/me/export")
async def export_my_data(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    interviews = (await db.execute(
        select(Interview).where(Interview.user_id == user.id).order_by(Interview.created_at.desc()).limit(500)
    )).scalars().all()
    resumes = (await db.execute(
        select(Resume).where(Resume.user_id == user.id).order_by(Resume.created_at.desc()).limit(200)
    )).scalars().all()
    return {
        "user": UserResponse.model_validate(user).model_dump(mode="json"),
        "interviews": [
            {
                "id": item.id,
                "status": item.status,
                "interview_type": item.interview_type,
                "title": item.title,
                "role": item.role,
                "company": item.company,
                "created_at": item.created_at.isoformat() if item.created_at else None,
                "completed_at": item.completed_at.isoformat() if item.completed_at else None,
            }
            for item in interviews
        ],
        "resumes": [
            {
                "id": item.id,
                "interview_id": item.interview_id,
                "filename": item.filename,
                "content_type": item.content_type,
                "size_bytes": item.size_bytes,
                "created_at": item.created_at.isoformat() if item.created_at else None,
            }
            for item in resumes
        ],
        "exported_at": datetime.now(timezone.utc).isoformat(),
    }