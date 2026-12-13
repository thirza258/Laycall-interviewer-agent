from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

OrgRole = Literal["owner", "admin", "hr_manager", "interviewer", "member"]


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str | None = Field(default=None, max_length=120, pattern="^[a-z0-9-]+$")


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    settings: dict | None = None
    plan_slug: str | None = Field(default=None, max_length=40)


class OrganizationResponse(BaseModel):
    id: str
    name: str
    slug: str
    owner_id: str
    plan_slug: str
    role: str | None = None
    member_count: int = 0
    created_at: datetime


class MemberResponse(BaseModel):
    user_id: str
    email: str | None = None
    display_name: str | None = None
    role: str
    status: str
    joined_at: datetime


class InvitationCreate(BaseModel):
    email: EmailStr
    role: OrgRole = "member"


class InvitationResponse(BaseModel):
    id: str
    email: str
    role: str
    expires_at: datetime
    accepted_at: datetime | None = None
    created_at: datetime


class JoinOrganization(BaseModel):
    token: str = Field(min_length=10, max_length=500)


class MemberRoleUpdate(BaseModel):
    role: OrgRole


class TemplateCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    role: str | None = Field(default=None, max_length=200)
    seniority: str | None = Field(default=None, max_length=40)
    department: str | None = Field(default=None, max_length=120)
    duration_minutes: int | None = Field(default=None, ge=5, le=240)
    competencies: list[str] = Field(default_factory=list, max_length=50)
    stages: list[dict] = Field(default_factory=list, max_length=20)
    config: dict = Field(default_factory=dict)


class TemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    role: str | None = None
    seniority: str | None = None
    department: str | None = None
    duration_minutes: int | None = Field(default=None, ge=5, le=240)
    competencies: list[str] | None = None
    stages: list[dict] | None = None
    config: dict | None = None


class TemplateResponse(BaseModel):
    id: str
    name: str
    role: str | None = None
    seniority: str | None = None
    department: str | None = None
    duration_minutes: int | None = None
    competencies: list
    stages: list
    config: dict
    created_at: datetime


class LibraryQuestionCreate(BaseModel):
    question: str = Field(min_length=5, max_length=4000)
    role: str | None = Field(default=None, max_length=200)
    competency: str | None = Field(default=None, max_length=120)
    question_type: str = Field(default="behavioral", max_length=40)
    difficulty: str | None = Field(default=None, max_length=20)
    guidance: str | None = Field(default=None, max_length=4000)


class LibraryQuestionResponse(BaseModel):
    id: str
    question: str
    role: str | None = None
    competency: str | None = None
    question_type: str
    difficulty: str | None = None
    guidance: str | None = None
    is_active: bool
    created_at: datetime


class FrameworkCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    role: str | None = Field(default=None, max_length=200)
    seniority: str | None = Field(default=None, max_length=40)
    competencies: list[dict] = Field(default_factory=list, max_length=50)


class FrameworkResponse(BaseModel):
    id: str
    name: str
    role: str | None = None
    seniority: str | None = None
    competencies: list
    is_active: bool
    created_at: datetime