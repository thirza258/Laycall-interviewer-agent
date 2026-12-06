from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class VoiceSessionCreate(BaseModel):
    interview_id: int | None = None


class VoiceSegmentCreate(BaseModel):
    role: Literal["interviewer", "candidate"]
    text: str = Field(min_length=1, max_length=10000)
    duration_seconds: float | None = Field(default=None, ge=0, le=600)
    started_at: datetime | None = None


class VoiceSessionUpdate(BaseModel):
    audio_consent: bool | None = None
    duration_seconds: float | None = Field(default=None, ge=0, le=36000)


class VoiceSessionResponse(BaseModel):
    id: str
    interview_id: int | None = None
    status: str
    transcript: list
    audio_consent: bool
    has_audio: bool
    duration_seconds: float
    speech_feedback: dict | None = None
    created_at: datetime
    updated_at: datetime