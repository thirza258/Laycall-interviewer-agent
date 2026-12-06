from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class AssessmentCreate(BaseModel):
    role: str = Field(min_length=2, max_length=200)
    seniority: Literal["intern", "junior", "mid", "senior", "lead"] = "mid"
    domain: str | None = Field(default=None, max_length=120)
    assessment_type: Literal["mixed", "multiple_choice", "short_answer", "scenario"] = "mixed"
    question_count: int = Field(default=8, ge=5, le=15)


class AssessmentAnswer(BaseModel):
    question_id: int
    response: str = Field(min_length=1, max_length=8000)


class AssessmentSubmit(BaseModel):
    answers: list[AssessmentAnswer] = Field(min_length=1, max_length=20)


class AssessmentQuestionPublic(BaseModel):
    id: int
    sequence: int
    competency: str
    question: str
    question_type: str
    options: list[str]


class AssessmentResponse(BaseModel):
    id: str
    role: str
    seniority: str
    domain: str | None = None
    assessment_type: str
    status: str
    questions: list[AssessmentQuestionPublic] = Field(default_factory=list)
    started_at: datetime
    completed_at: datetime | None = None


class AssessmentResultResponse(BaseModel):
    id: str
    status: str
    score: float | None = None
    confidence: float | None = None
    competency_scores: list[dict] = Field(default_factory=list)
    weak_areas: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "This is a practice assessment generated from a reviewed internal question bank. "
        "It is not a certified professional qualification."
    )