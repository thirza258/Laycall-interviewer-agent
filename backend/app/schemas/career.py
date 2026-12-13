from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class RoadmapCreate(BaseModel):
    current_role: str = Field(min_length=2, max_length=200)
    target_role: str = Field(min_length=2, max_length=200)
    target_seniority: str | None = Field(default=None, max_length=40)
    target_industry: str | None = Field(default=None, max_length=120)
    timeline_months: int | None = Field(default=None, ge=1, le=120)
    goals: str | None = Field(default=None, max_length=4000)


class MilestoneUpdate(BaseModel):
    status: Literal["pending", "in_progress", "completed"] | None = None
    evidence: str | None = Field(default=None, max_length=4000)


class MilestoneResponse(BaseModel):
    id: str
    sequence: int
    title: str
    description: str | None = None
    skills: list
    projects: list
    interview_prep: list
    assessment_checkpoint: dict
    status: str
    evidence: str | None = None
    completed_at: datetime | None = None


class RoadmapResponse(BaseModel):
    id: str
    current_role: str
    target_role: str
    target_seniority: str | None = None
    target_industry: str | None = None
    timeline_months: int | None = None
    status: str
    summary: str | None = None
    skill_profile: dict
    gaps: list
    milestones: list[MilestoneResponse] = Field(default_factory=list)
    generated_at: datetime


class RoadmapRevision(BaseModel):
    target_role: str | None = None
    target_seniority: str | None = None
    target_industry: str | None = None
    timeline_months: int | None = Field(default=None, ge=1, le=120)
    goals: str | None = Field(default=None, max_length=4000)