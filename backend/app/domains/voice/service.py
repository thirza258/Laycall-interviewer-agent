"""Voice interview sessions.

Audio capture and speech recognition run on the client (browser Web Speech or
Android's speech recognizer); this service stores the reviewed transcript and
optional audio, and computes transparent communication-coaching metrics.
"""
from __future__ import annotations

import io
import logging
import re
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ConflictError, NotFoundError
from app.core.minio_client import MinIOClient
from app.db.models.advanced import VoiceSession

logger = logging.getLogger(__name__)

FILLERS = {"um", "uh", "erm", "ah", "like", "you know", "sort of", "kind of", "basically"}


class VoiceService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, *, user_id: str, interview_id: int | None) -> VoiceSession:
        session = VoiceSession(id=str(uuid.uuid4()), user_id=user_id,
                               interview_id=interview_id, transcript=[], status="active")
        self.db.add(session)
        await self.db.commit()
        await self.db.refresh(session)
        return session

    async def get(self, session_id: str) -> VoiceSession:
        session = await self.db.get(VoiceSession, session_id)
        if session is None:
            raise NotFoundError("Voice session not found")
        return session

    async def append_segment(self, session: VoiceSession, segment: dict) -> VoiceSession:
        if session.status != "active":
            raise ConflictError("This voice session is closed.")
        transcript = list(session.transcript or [])
        transcript.append({**segment, "created_at": datetime.now(timezone.utc).isoformat()})
        session.transcript = transcript
        if segment.get("duration_seconds"):
            session.duration_seconds = float(session.duration_seconds or 0) + float(segment["duration_seconds"])
        await self.db.commit()
        await self.db.refresh(session)
        return session

    async def analyze(self, session: VoiceSession) -> dict:
        candidate_text = " ".join(
            segment.get("text", "") for segment in (session.transcript or [])
            if segment.get("role") == "candidate"
        )
        words = re.findall(r"[A-Za-z0-9']+", candidate_text)
        word_count = len(words)
        lowered = candidate_text.casefold()
        filler_count = sum(
            1 for filler in FILLERS
            for _ in re.finditer(rf"\b{re.escape(filler)}\b", lowered)
        )
        duration = float(session.duration_seconds or 0)
        wpm = round(word_count / (duration / 60), 1) if duration >= 1 else None
        feedback = {
            "word_count": word_count,
            "duration_seconds": round(duration, 1),
            "words_per_minute": wpm,
            "filler_count": filler_count,
            "filler_rate_per_100_words": round(filler_count / word_count * 100, 1) if word_count else None,
            "answer_count": sum(1 for segment in (session.transcript or []) if segment.get("role") == "candidate"),
            "notes": _pacing_notes(wpm, filler_count, word_count),
            "disclaimer": (
                "These are communication-coaching signals only. They are not an assessment of "
                "intelligence, competence or employability, and accents are not evaluated."
            ),
        }
        session.speech_feedback = feedback
        await self.db.commit()
        await self.db.refresh(session)
        return feedback

    async def attach_audio(self, session: VoiceSession, *, content: bytes, content_type: str,
                           extension: str) -> VoiceSession:
        if not session.audio_consent:
            raise ConflictError("Audio recording consent is required before uploading audio.")
        object_name = f"voice/{session.user_id}/{uuid.uuid4().hex}{extension}"
        MinIOClient.upload_fileobj(
            file_obj=io.BytesIO(content), object_name=object_name,
            file_size=len(content), content_type=content_type,
        )
        if session.audio_object:
            try:
                MinIOClient.delete_object(session.audio_object)
            except Exception:
                logger.warning("Could not remove previous audio object %s", session.audio_object)
        session.audio_object = object_name
        await self.db.commit()
        await self.db.refresh(session)
        return session

    async def delete_audio(self, session: VoiceSession) -> None:
        if session.audio_object:
            try:
                MinIOClient.delete_object(session.audio_object)
            except Exception as exc:
                logger.warning("Could not delete voice audio: %s", exc)
        session.audio_object = None
        await self.db.commit()

    async def delete(self, session: VoiceSession) -> None:
        await self.delete_audio(session)
        await self.db.delete(session)
        await self.db.commit()


def _pacing_notes(wpm: float | None, fillers: int, words: int) -> list[str]:
    notes: list[str] = []
    if wpm is not None and wpm > 180:
        notes.append("Your pace was fast (over 180 words per minute). Try deliberate pauses.")
    elif wpm is not None and wpm < 90 and words > 20:
        notes.append("Your pace was slow. Practise delivering complete answers with fewer hesitations.")
    if words and fillers / max(words, 1) > 0.04:
        notes.append("Filler words were frequent. Rehearse answers aloud and pause instead of filling silence.")
    if not notes:
        notes.append("Pacing and filler-word use were within a comfortable range.")
    return notes