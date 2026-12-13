from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
Password = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class RegisterRequest(BaseModel):
    email: EmailStr
    password: Password
    display_name: DisplayName


class LoginRequest(BaseModel):
    email: EmailStr
    password: Password


class RefreshRequest(BaseModel):
    refresh_token: str | None = Field(default=None, max_length=500)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_token: str | None = None
    user: "UserResponse"


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    headline: str | None = None
    location: str | None = None
    timezone: str = "UTC"
    target_role: str | None = None
    target_industry: str | None = None
    current_role: str | None = None
    seniority: str | None = None
    career_goals: str | None = None
    skills: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=lambda: ["en"])
    notification_preferences: dict[str, Any] = Field(default_factory=dict)
    ai_preferences: dict[str, Any] = Field(default_factory=dict)
    onboarding_completed: bool = False


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    display_name: str
    email_verified: bool = False
    is_admin: bool = False
    created_at: datetime
    profile: ProfileResponse | None = None


class ProfileUpdate(BaseModel):
    display_name: DisplayName | None = None
    headline: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    timezone: str | None = Field(default=None, max_length=64)
    target_role: str | None = Field(default=None, max_length=200)
    target_industry: str | None = Field(default=None, max_length=120)
    current_role: str | None = Field(default=None, max_length=200)
    seniority: str | None = Field(default=None, max_length=40)
    career_goals: str | None = Field(default=None, max_length=4000)
    skills: list[str] | None = Field(default=None, max_length=50)
    languages: list[str] | None = Field(default=None, max_length=10)
    notification_preferences: dict[str, Any] | None = None
    ai_preferences: dict[str, Any] | None = None
    onboarding_completed: bool | None = None


class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_agent: str | None = None
    ip_address: str | None = None
    created_at: datetime
    last_used_at: datetime | None = None
    expires_at: datetime
    current: bool = False


class PasswordChangeRequest(BaseModel):
    current_password: Password
    new_password: Password


class EmailChangeRequest(BaseModel):
    new_email: EmailStr
    password: Password


class DeleteAccountRequest(BaseModel):
    password: Password = ""


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=10, max_length=500)
    new_password: Password


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10, max_length=500)


class OAuthExchangeRequest(BaseModel):
    code: str = Field(min_length=10, max_length=500)


class MessageResponse(BaseModel):
    message: str


UserResponse.model_rebuild()