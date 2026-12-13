"""HR interviewer practice: personas, sessions and interviewer feedback."""
from __future__ import annotations

import logging
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.persona_generator import PersonaGeneratorAgent
from app.core.security.audit import record_audit
from app.core.security.deps import require_verified_user
from app.core.security.permissions import get_hr_interview_for_user, get_org_membership, require_org_role
from app.db.models.hr_interview import HrInterview
from app.db.models.identity import User
from app.db.models.performance import InterviewerEvaluation
from app.db.session import get_db
from app.llm.client import OpenRouterClient, get_openrouter_client
from app.schemas.hr_interview import (
    CandidateProfile,
    HrInterviewCreate,
    HrInterviewResponse,
    HrPersonaRequest,
    HrQuestionCreate,
)
from app.services.hr_interview_service import HrInterviewService

router = APIRouter(prefix="/api/v1/hr-interviews", tags=["HR practice"])
logger = logging.getLogger(__name__)


@router.post("/personas/generate", response_model=CandidateProfile)
async def generate_persona(
    payload: HrPersonaRequest,
    user: User = Depends(require_verified_user),
    llm: OpenRouterClient = Depends(get_openrouter_client),
):
    try:
        return await PersonaGeneratorAgent(llm).generate(payload)
    except Exception as exc:
        logger.warning("Persona generation failed: %s", exc)
        raise HTTPException(503, "Could not generate a candidate persona right now. Please try again.") from exc


@router.get("", response_model=dict)
async def list_hr_interviews(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_verified_user),
):
    total = (await db.execute(
        select(func.count(HrInterview.id)).where(HrInterview.user_id == user.id)
    )).scalar_one()
    rows = (await db.execute(
        select(HrInterview).where(HrInterview.user_id == user.id)
        .order_by(HrInterview.created_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()
    return {
        "items": [HrInterviewResponse.model_validate(row).model_dump(mode="json") for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("", response_model=HrInterviewResponse, status_code=201)
async def create_hr_interview(payload: HrInterviewCreate, request: Request,
                              db: AsyncSession = Depends(get_db),
                              user: User = Depends(require_verified_user)):
    if payload.organization_id:
        membership = await get_org_membership(db, payload.organization_id, user, request=request)
        require_org_role(membership, "interviewer")

    profile = payload.profile.model_dump(exclude_none=True, exclude_unset=True)
    existing = await db.get(HrInterview, str(payload.id))
    if existing is None:
        interview = HrInterview(
            id=str(payload.id),
            user_id=user.id,
            organization_id=payload.organization_id,
            profile=profile,
            scenario_type=payload.scenario_type,
        )
        db.add(interview)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            existing = await db.get(HrInterview, str(payload.id))
            if existing is None:
                raise
        else:
            await db.refresh(interview)
            await record_audit(db, action="hr_interview.created", user_id=user.id,
                               resource_type="hr_interview", resource_id=interview.id)
            await db.commit()
            return interview
    if existing.user_id != user.id:
        raise HTTPException(404, "HR interview not found")
    if existing.profile != profile or existing.scenario_type != payload.scenario_type:
        raise HTTPException(409, "This session ID already belongs to a different candidate profile.")
    return existing


@router.get("/{session_id}", response_model=HrInterviewResponse)
async def get_hr_interview(session_id: UUID, request: Request, db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_verified_user)):
    return await get_hr_interview_for_user(db, str(session_id), user, request=request)


@router.post("/{session_id}/questions", response_model=HrInterviewResponse)
async def ask_candidate(
    session_id: UUID, payload: HrQuestionCreate, request: Request,
    db: AsyncSession = Depends(get_db), user: User = Depends(require_verified_user),
    llm: OpenRouterClient = Depends(get_openrouter_client),
):
    await get_hr_interview_for_user(db, str(session_id), user, request=request)
    return await HrInterviewService(db, llm).ask(str(session_id), payload)


@router.post("/{session_id}/finish", response_model=HrInterviewResponse)
async def finish_hr_interview(
    session_id: UUID, request: Request, db: AsyncSession = Depends(get_db),
    user: User = Depends(require_verified_user),
    llm: OpenRouterClient = Depends(get_openrouter_client),
):
    await get_hr_interview_for_user(db, str(session_id), user, request=request)
    interview = await HrInterviewService(db, llm).finish(str(session_id))
    if interview.feedback:
        existing = (await db.execute(
            select(InterviewerEvaluation).where(
                InterviewerEvaluation.hr_interview_id == interview.id
            )
        )).scalar_one_or_none()
        if existing is None:
            feedback = interview.feedback
            covered = len(feedback.get("covered_skills", []))
            total_skills = max(1, len(interview.profile.get("skills", [])))
            db.add(InterviewerEvaluation(
                id=str(uuid4()),
                user_id=user.id,
                organization_id=interview.organization_id,
                hr_interview_id=interview.id,
                question_quality=feedback.get("question_quality"),
                follow_up_score=feedback.get("follow_up_quality"),
                competency_coverage=round(covered / total_skills, 2),
                feedback=feedback,
            ))
            await db.commit()
    return interview


@router.delete("/{session_id}", status_code=204)
async def delete_hr_interview(session_id: UUID, request: Request, db: AsyncSession = Depends(get_db),
                              user: User = Depends(require_verified_user)):
    interview = await get_hr_interview_for_user(db, str(session_id), user, request=request)
    await db.delete(interview)
    await record_audit(db, action="hr_interview.deleted", user_id=user.id,
                       resource_type="hr_interview", resource_id=str(session_id))
    await db.commit()