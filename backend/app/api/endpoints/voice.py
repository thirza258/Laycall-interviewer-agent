"""Voice interview API: transcript, consent-controlled audio and coaching metrics."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security.audit import record_audit
from app.core.security.deps import require_verified_user
from app.core.security.permissions import get_interview_for_user, get_voice_session_for_user
from app.db.models.advanced import VoiceSession
from app.db.models.identity import User
from app.db.session import get_db
from app.domains.billing.service import SubscriptionService
from app.domains.voice.service import VoiceService
from app.schemas.voice import (
    VoiceSegmentCreate,
    VoiceSessionCreate,
    VoiceSessionResponse,
    VoiceSessionUpdate,
)
from app.services.metering import record_usage

router = APIRouter(prefix="/api/v1/voice", tags=["voice"])

ALLOWED_AUDIO = {
    ".webm": {"audio/webm", "video/webm"},
    ".wav": {"audio/wav", "audio/x-wav", "audio/wave"},
    ".m4a": {"audio/mp4", "audio/m4a", "audio/x-m4a"},
    ".mp3": {"audio/mpeg"},
    ".ogg": {"audio/ogg"},
}
MAX_AUDIO_BYTES = 25 * 1024 * 1024


def _response(session: VoiceSession) -> VoiceSessionResponse:
    return VoiceSessionResponse(
        id=session.id,
        interview_id=session.interview_id,
        status=session.status,
        transcript=session.transcript or [],
        audio_consent=session.audio_consent,
        has_audio=bool(session.audio_object),
        duration_seconds=session.duration_seconds,
        speech_feedback=session.speech_feedback,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


@router.post("/sessions", response_model=VoiceSessionResponse, status_code=201)
async def create_session(payload: VoiceSessionCreate, request: Request,
                         db: AsyncSession = Depends(get_db),
                         user: User = Depends(require_verified_user)):
    if payload.interview_id is not None:
        await get_interview_for_user(db, payload.interview_id, user, request=request)
    await SubscriptionService(db).check_feature(user.id, "voice")
    session = await VoiceService(db).create(user_id=user.id, interview_id=payload.interview_id)
    return _response(session)


@router.get("/sessions", response_model=dict)
async def list_sessions(db: AsyncSession = Depends(get_db),
                        user: User = Depends(require_verified_user)):
    rows = (await db.execute(
        select(VoiceSession).where(VoiceSession.user_id == user.id)
        .order_by(VoiceSession.created_at.desc()).limit(100)
    )).scalars().all()
    return {"items": [_response(row).model_dump(mode="json") for row in rows]}


@router.get("/sessions/{session_id}", response_model=VoiceSessionResponse)
async def get_session(session_id: str, request: Request, db: AsyncSession = Depends(get_db),
                      user: User = Depends(require_verified_user)):
    return _response(await get_voice_session_for_user(db, session_id, user, request=request))


@router.patch("/sessions/{session_id}", response_model=VoiceSessionResponse)
async def update_session(session_id: str, payload: VoiceSessionUpdate, request: Request,
                         db: AsyncSession = Depends(get_db),
                         user: User = Depends(require_verified_user)):
    session = await get_voice_session_for_user(db, session_id, user, request=request)
    if payload.audio_consent is not None:
        session.audio_consent = payload.audio_consent
        if not payload.audio_consent:
            await VoiceService(db).delete_audio(session)
    if payload.duration_seconds is not None:
        session.duration_seconds = payload.duration_seconds
    await db.commit()
    await db.refresh(session)
    return _response(session)


@router.post("/sessions/{session_id}/transcript", response_model=VoiceSessionResponse)
async def append_transcript(session_id: str, payload: VoiceSegmentCreate, request: Request,
                            db: AsyncSession = Depends(get_db),
                            user: User = Depends(require_verified_user)):
    session = await get_voice_session_for_user(db, session_id, user, request=request)
    await SubscriptionService(db).check_quota(user.id, "voice_minutes_per_month")
    session = await VoiceService(db).append_segment(session, payload.model_dump())
    if payload.duration_seconds:
        await record_usage(db, user_id=user.id, kind="voice_minutes",
                           quantity=payload.duration_seconds / 60, meta={"session_id": session.id})
    return _response(session)


@router.post("/sessions/{session_id}/analyze")
async def analyze_session(session_id: str, request: Request, db: AsyncSession = Depends(get_db),
                          user: User = Depends(require_verified_user)):
    session = await get_voice_session_for_user(db, session_id, user, request=request)
    return {"session_id": session.id, "speech_feedback": await VoiceService(db).analyze(session)}


@router.post("/sessions/{session_id}/audio", response_model=VoiceSessionResponse)
async def upload_audio(session_id: str, request: Request, file: UploadFile = File(...),
                       db: AsyncSession = Depends(get_db),
                       user: User = Depends(require_verified_user)):
    session = await get_voice_session_for_user(db, session_id, user, request=request)
    extension = Path(file.filename or "").suffix.lower()
    if extension not in ALLOWED_AUDIO:
        raise HTTPException(400, "Unsupported audio format. Use webm, wav, m4a, mp3 or ogg.")
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type and content_type not in ALLOWED_AUDIO[extension] and content_type != "application/octet-stream":
        raise HTTPException(415, "Audio content type does not match the file extension.")
    content = await file.read(MAX_AUDIO_BYTES + 1)
    if len(content) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Audio is larger than 25 MB.")
    if not content:
        raise HTTPException(400, "Audio file is empty.")
    try:
        session = await VoiceService(db).attach_audio(
            session, content=content,
            content_type=content_type or next(iter(ALLOWED_AUDIO[extension])),
            extension=extension,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, "Audio storage is unavailable.") from exc
    await record_audit(db, action="voice.audio.uploaded", user_id=user.id,
                       resource_type="voice_session", resource_id=session.id)
    await db.commit()
    return _response(session)


@router.delete("/sessions/{session_id}/audio", status_code=204)
async def delete_audio(session_id: str, request: Request, db: AsyncSession = Depends(get_db),
                       user: User = Depends(require_verified_user)):
    session = await get_voice_session_for_user(db, session_id, user, request=request)
    await VoiceService(db).delete_audio(session)
    await record_audit(db, action="voice.audio.deleted", user_id=user.id,
                       resource_type="voice_session", resource_id=session.id)
    await db.commit()


@router.delete("/sessions/{session_id}", status_code=204)
async def delete_session(session_id: str, request: Request, db: AsyncSession = Depends(get_db),
                         user: User = Depends(require_verified_user)):
    session = await get_voice_session_for_user(db, session_id, user, request=request)
    await VoiceService(db).delete(session)