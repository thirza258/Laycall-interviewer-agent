"""Central resource-authorization helpers.

Every user-owned lookup goes through these functions. Cross-user access is
reported as 404 rather than 403 so the API does not confirm that a guessed
identifier exists.
"""
from __future__ import annotations

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError, NotFoundError
from app.core.security.audit import record_audit_detached
from app.core.security.deps import client_meta
from app.db.models.advanced import CodingSession, SystemDesignSession, VoiceSession
from app.db.models.hr_interview import HrInterview
from app.db.models.identity import User
from app.db.models.interview import Interview
from app.db.models.job import Job
from app.db.models.organization import Organization, OrganizationMember
from app.db.models.resume import Resume

ORG_ROLE_RANK = {
    "member": 1,
    "interviewer": 2,
    "hr_manager": 3,
    "admin": 4,
    "owner": 5,
}


async def _deny(request: Request | None, user: User, resource_type: str, resource_id) -> None:
    if request is not None:
        ip, ua = client_meta(request)
        await record_audit_detached(
            action="authorization.denied",
            user_id=user.id,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip,
            user_agent=ua,
        )


def _is_admin(user: User) -> bool:
    return bool(user.is_admin)


async def get_interview_for_user(
    db: AsyncSession,
    interview_id: int,
    user: User,
    *,
    request: Request | None = None,
) -> Interview:
    interview = await db.get(Interview, interview_id)
    if interview is None:
        raise NotFoundError("Interview not found")
    if interview.user_id != user.id and not _is_admin(user):
        await _deny(request, user, "interview", interview_id)
        raise NotFoundError("Interview not found")
    return interview


async def get_resume_for_user(
    db: AsyncSession,
    resume_id: int,
    user: User,
    *,
    request: Request | None = None,
) -> Resume:
    resume = await db.get(Resume, resume_id)
    if resume is None:
        raise NotFoundError("Resume not found")
    if resume.user_id != user.id and not _is_admin(user):
        await _deny(request, user, "resume", resume_id)
        raise NotFoundError("Resume not found")
    return resume


async def get_hr_interview_for_user(
    db: AsyncSession,
    session_id: str,
    user: User,
    *,
    request: Request | None = None,
) -> HrInterview:
    interview = await db.get(HrInterview, session_id)
    if interview is None:
        raise NotFoundError("HR interview not found")
    if interview.user_id != user.id and not _is_admin(user):
        await _deny(request, user, "hr_interview", session_id)
        raise NotFoundError("HR interview not found")
    return interview


async def get_job_for_user(
    db: AsyncSession,
    job_id: str,
    user: User,
    *,
    request: Request | None = None,
) -> Job:
    job = await db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    if job.user_id != user.id and not _is_admin(user):
        await _deny(request, user, "job", job_id)
        raise NotFoundError("Job not found")
    return job


async def get_coding_session_for_user(
    db: AsyncSession, session_id: str, user: User, *, request: Request | None = None
) -> CodingSession:
    session = await db.get(CodingSession, session_id)
    if session is None or (session.user_id != user.id and not _is_admin(user)):
        await _deny(request, user, "coding_session", session_id)
        raise NotFoundError("Coding session not found")
    return session


async def get_system_design_for_user(
    db: AsyncSession, session_id: str, user: User, *, request: Request | None = None
) -> SystemDesignSession:
    session = await db.get(SystemDesignSession, session_id)
    if session is None or (session.user_id != user.id and not _is_admin(user)):
        await _deny(request, user, "system_design_session", session_id)
        raise NotFoundError("System design session not found")
    return session


async def get_voice_session_for_user(
    db: AsyncSession, session_id: str, user: User, *, request: Request | None = None
) -> VoiceSession:
    session = await db.get(VoiceSession, session_id)
    if session is None or (session.user_id != user.id and not _is_admin(user)):
        await _deny(request, user, "voice_session", session_id)
        raise NotFoundError("Voice session not found")
    return session


async def get_org_membership(
    db: AsyncSession,
    organization_id: str,
    user: User,
    *,
    request: Request | None = None,
    allow_admin_override: bool = True,
) -> OrganizationMember:
    membership = (await db.execute(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.user_id == user.id,
            OrganizationMember.status == "active",
        )
    )).scalar_one_or_none()
    if membership is not None:
        return membership
    if allow_admin_override and user.is_admin:
        org = await db.get(Organization, organization_id)
        if org is None:
            raise NotFoundError("Organization not found")
        # Synthetic owner membership for the platform administrator. It is
        # not persisted, so it cannot leak through member listings.
        return OrganizationMember(
            organization_id=organization_id, user_id=user.id, role="owner", status="active"
        )
    await _deny(request, user, "organization", organization_id)
    raise NotFoundError("Organization not found")


def require_org_role(membership: OrganizationMember, *roles: str) -> None:
    if membership.role not in roles and ORG_ROLE_RANK.get(membership.role, 0) < max(
        ORG_ROLE_RANK.get(role, 99) for role in roles
    ):
        raise ForbiddenError("Your organization role does not permit this action.")


def ensure_org_access(membership: OrganizationMember, organization_id: str) -> None:
    """Defence in depth: block a membership used with a different tenant ID."""
    if membership.organization_id != organization_id:
        raise ForbiddenError("You do not have access to this organization.")