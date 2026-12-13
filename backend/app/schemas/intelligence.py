from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class EvidenceItem(BaseModel):
    answer_excerpt: str = Field(min_length=1, max_length=1000)
    assessment: str = Field(min_length=1, max_length=1000)


class CompetencyAssessment(BaseModel):
    competency: str = Field(min_length=1, max_length=120)
    score: int = Field(ge=1, le=5)
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    recommendation: str | None = None


class FollowUpDecision(BaseModel):
    ask_follow_up: bool
    question: str | None = Field(default=None, max_length=2000)
    follow_up_type: Literal[
        "clarification", "technical_deep_dive", "practical_example",
        "trade_off", "failure_scenario", "star",
    ] | None = None
    competency: str | None = Field(default=None, max_length=120)
    rationale: str | None = Field(default=None, max_length=1000)
    difficulty: Literal["easy", "medium", "hard"] | None = None


class NextQuestionRequest(BaseModel):
    last_question_id: int | None = Field(default=None, gt=0)


class CoverageResponse(BaseModel):
    interview_id: int
    assessed: list[dict]
    uncovered: list[str]
    total_questions: int
    answered_questions: int


class CompetencyEvaluationResponse(BaseModel):
    id: int
    competency: str
    score: int
    confidence: float
    evidence: list[dict]
    missing_evidence: list[str]
    recommendation: str | None = None


class CoachingPlanCreate(BaseModel):
    interview_id: int | None = None
    target_role: str | None = Field(default=None, max_length=200)
    goals: str | None = Field(default=None, max_length=4000)


class CoachingItemUpdate(BaseModel):
    status: Literal["pending", "in_progress", "completed"]


class CoachingProgressCreate(BaseModel):
    plan_id: str
    item_id: str | None = None
    note: str | None = Field(default=None, max_length=2000)
    evidence: str | None = Field(default=None, max_length=4000)
    progress_percent: int = Field(default=0, ge=0, le=100)


class CoachingItemResponse(BaseModel):
    id: str
    sequence: int
    competency: str
    objective: str
    current_level: str | None = None
    target_level: str | None = None
    activities: list
    exercises: list
    estimated_effort: str | None = None
    completion_criteria: str | None = None
    status: str
    completed_at: datetime | None = None


class CoachingPlanResponse(BaseModel):
    id: str
    title: str
    status: str
    source_interview_id: int | None = None
    target_role: str | None = None
    summary: str | None = None
    focus_competencies: list
    verified_capabilities: list
    ai_suggestions: list
    items: list[CoachingItemResponse] = Field(default_factory=list)
    created_at: datetime


class PerformanceResponse(BaseModel):
    interviews_completed: int
    average_score: float | None = None
    technical_average: float | None = None
    communication_average: float | None = None
    competencies: list[dict] = Field(default_factory=list)
    trend: list[dict] = Field(default_factory=list)
    milestones: list[dict] = Field(default_factory=list)
    improvements: dict = Field(default_factory=dict)