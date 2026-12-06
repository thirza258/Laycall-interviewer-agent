"""Skill assessment API."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security.audit import record_audit
from app.core.security.deps import require_verified_user
from app.db.models.identity import User
from app.db.session import get_db
from app.domains.assessments.service import AssessmentService
from app.domains.billing.service import SubscriptionService
from app.llm.client import OpenRouterClient, get_openrouter_client
from app.schemas.assessments import (
    AssessmentCreate,
    AssessmentQuestionPublic,
    AssessmentResponse,
    AssessmentResultResponse,
    AssessmentSubmit,
)

router = APIRouter(prefix="/api/v1/assessments", tags=["assessments"])


async def _response(service: AssessmentService, assessment) -> AssessmentResponse:
    questions = await service.questions(assessment.id)
    return AssessmentResponse(
        id=assessment.id,
        role=assessment.role,
        seniority=assessment.seniority,
        domain=assessment.domain,
        assessment_type=assessment.assessment_type,
        status=assessment.status,
        questions=[
            AssessmentQuestionPublic(
                id=item.id, sequence=item.sequence, competency=item.competency,
                question=item.question, question_type=item.question_type,
                options=item.options or [],
            )
            for item in questions
        ],
        started_at=assessment.started_at,
        completed_at=assessment.completed_at,
    )


def _result(assessment) -> AssessmentResultResponse:
    results = assessment.results or {}
    return AssessmentResultResponse(
        id=assessment.id,
        status=assessment.status,
        score=assessment.score,
        confidence=assessment.confidence,
        competency_scores=results.get("competency_scores", []),
        weak_areas=results.get("weak_areas", []),
        next_steps=results.get("next_steps", []),
    )


@router.post("", response_model=AssessmentResponse, status_code=201)
async def create_assessment(payload: AssessmentCreate, db: AsyncSession = Depends(get_db),
                            user: User = Depends(require_verified_user)):
    subscriptions = SubscriptionService(db)
    await subscriptions.check_feature(user.id, "assessments")
    await subscriptions.check_quota(user.id, "assessments_per_month")
    assessment = await AssessmentService(db).create(
        user_id=user.id, role=payload.role, seniority=payload.seniority,
        domain=payload.domain, assessment_type=payload.assessment_type,
        question_count=payload.question_count,
    )
    from app.services.metering import record_usage
    await record_usage(db, user_id=user.id, kind="assessment")
    await record_audit(db, action="assessment.created", user_id=user.id,
                       resource_type="skill_assessment", resource_id=assessment.id)
    await db.commit()
    return await _response(AssessmentService(db), assessment)


@router.get("", response_model=list[AssessmentResponse])
async def list_assessments(db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_verified_user)):
    service = AssessmentService(db)
    rows = await service.list_assessments(user.id)
    return [await _response(service, row) for row in rows]


@router.get("/{assessment_id}", response_model=AssessmentResponse)
async def get_assessment(assessment_id: str, db: AsyncSession = Depends(get_db),
                         user: User = Depends(require_verified_user)):
    service = AssessmentService(db)
    return await _response(service, await service.get(user.id, assessment_id))


@router.post("/{assessment_id}/submit", response_model=AssessmentResultResponse)
async def submit_assessment(assessment_id: str, payload: AssessmentSubmit,
                            db: AsyncSession = Depends(get_db),
                            user: User = Depends(require_verified_user),
                            llm: OpenRouterClient = Depends(get_openrouter_client)):
    service = AssessmentService(db, llm)
    await service.get(user.id, assessment_id)
    assessment = await service.submit(
        user.id, assessment_id, [answer.model_dump() for answer in payload.answers]
    )
    await record_audit(db, action="assessment.completed", user_id=user.id,
                       resource_type="skill_assessment", resource_id=assessment.id)
    await db.commit()
    return _result(assessment)


@router.get("/{assessment_id}/results", response_model=AssessmentResultResponse)
async def assessment_results(assessment_id: str, db: AsyncSession = Depends(get_db),
                             user: User = Depends(require_verified_user)):
    assessment = await AssessmentService(db).get(user.id, assessment_id)
    return _result(assessment)