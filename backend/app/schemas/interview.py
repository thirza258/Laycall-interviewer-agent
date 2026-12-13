from pydantic import BaseModel, Field, ConfigDict, StringConstraints
from datetime import datetime
from typing import Annotated, Any, Optional

JobDescriptionText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10)]


class JobDescriptionCreate(BaseModel):
    raw_text: JobDescriptionText = Field(..., description="Full job description text")


class InterviewCreate(BaseModel):
    job_description: JobDescriptionText = Field(..., description="Job description to store")
    resume_id: Optional[int] = Field(None, gt=0, description="ID of the resume to associate with this interview")
    title: Optional[str] = Field(None, max_length=200)
    company: Optional[str] = Field(None, max_length=200)
    role: Optional[str] = Field(None, max_length=200)
    experience_level: Optional[str] = Field(None, max_length=40)
    interview_type: Optional[str] = Field(None, max_length=30)
    difficulty: Optional[str] = Field(None, max_length=20)
    language: Optional[str] = Field(None, max_length=10)
    duration_minutes: Optional[int] = Field(None, ge=5, le=240)
    target_competencies: Optional[list[str]] = Field(None, max_length=30)


class InterviewUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=200)
    company: Optional[str] = Field(None, max_length=200)
    role: Optional[str] = Field(None, max_length=200)
    experience_level: Optional[str] = Field(None, max_length=40)
    difficulty: Optional[str] = Field(None, max_length=20)
    language: Optional[str] = Field(None, max_length=10)
    duration_minutes: Optional[int] = Field(None, ge=5, le=240)
    target_competencies: Optional[list[str]] = Field(None, max_length=30)
    config: Optional[dict[str, Any]] = None


class InterviewStatusUpdate(BaseModel):
    status: str = Field(..., max_length=30)


class JobDescriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    interview_id: int
    raw_text: str
    created_at: datetime


class InterviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: str
    created_at: datetime
    job_description: Optional[JobDescriptionResponse] = None
    interview_type: str = "candidate"
    title: Optional[str] = None
    company: Optional[str] = None
    role: Optional[str] = None
    experience_level: Optional[str] = None
    difficulty: Optional[str] = None
    language: str = "en"
    duration_minutes: Optional[int] = None
    target_competencies: list[str] = Field(default_factory=list)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class InterviewSummary(BaseModel):
    id: int
    status: str
    interview_type: str
    title: Optional[str] = None
    company: Optional[str] = None
    role: Optional[str] = None
    experience_level: Optional[str] = None
    difficulty: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    question_count: int = 0
    answered_count: int = 0
    overall_score: Optional[float] = None
    has_report: bool = False


class InterviewListResponse(BaseModel):
    items: list[InterviewSummary]
    total: int
    page: int
    page_size: int


class InterviewDetailResponse(InterviewSummary):
    language: str = "en"
    duration_minutes: Optional[int] = None
    target_competencies: list[str] = Field(default_factory=list)
    job_description: Optional[JobDescriptionResponse] = None
    evaluation_status: str = "not_started"
    report: Optional[dict[str, Any]] = None


class DashboardStats(BaseModel):
    total_interviews: int = 0
    completed_interviews: int = 0
    in_progress_interviews: int = 0
    average_score: Optional[float] = None
    recent: list[InterviewSummary] = Field(default_factory=list)
    recent_reports: list[InterviewSummary] = Field(default_factory=list)