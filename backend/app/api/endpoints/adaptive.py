"""Adaptive next-question, competency coverage and evidence evaluations."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.competency_evaluator import CompetencyEvaluationAgent
from app.core.errors import NotFoundError
from app.core.security.deps import require_verified_user
from app.core.security.permissions import get_interview_for_user
from app.db.models.answer import Answer
from app.db.models.competency import CompetencyEvaluation
from app.db.models.identity import User
from app.db.models.question import Question
from app.db.session import get_db
from app.domains.interviews.adaptive_service import AdaptiveInterviewService
from app.llm.client import OpenRouterClient, get_openrouter_client
from app.schemas.intelligence import (
    CompetencyEvaluationResponse,
    CoverageResponse,
    NextQuestionRequest,
)
from app.schemas.question import QuestionResponse

router = APIRouter(prefix="/api/v1/interviews", tags=["adaptive interviews"])
logger = logging.getLogger(__name__)


class CompetencyEvaluateRequest(BaseModel):
    competency: str | None = Field(default=None, max_length=120)


@router.post("/{interview_id}/next-question", response_model=QuestionResponse)
async def next_question(
    interview_id: int,
    payload: NextQuestionRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_verified_user),
    llm: OpenRouterClient = Depends(get_openrouter_client),
):
    interview = await get_interview_for_user(db, interview_id, user, request=request)
    question = await AdaptiveInterviewService(db, llm).next_question(interview, payload.last_question_id)
    return QuestionResponse(
        question_id=question.id,
        question=question.question,
        difficulty=question.difficulty,
        competency=question.competency,
        is_follow_up=question.is_follow_up,
        rationale=question.rationale,
    )


@router.get("/{interview_id}/coverage", response_model=CoverageResponse)
async def competency_coverage(interview_id: int, request: Request,
                              db: AsyncSession = Depends(get_db),
                              user: User = Depends(require_verified_user),
                              llm: OpenRouterClient = Depends(get_openrouter_client)):
    await get_interview_for_user(db, interview_id, user, request=request)
    return await AdaptiveInterviewService(db, llm).coverage(interview_id)


@router.post("/{interview_id}/answers/{answer_id}/competency-evaluate",
             response_model=CompetencyEvaluationResponse)
async def evaluate_competency(
    interview_id: int,
    answer_id: int,
    payload: CompetencyEvaluateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_verified_user),
    llm: OpenRouterClient = Depends(get_openrouter_client),
):
    await get_interview_for_user(db, interview_id, user, request=request)
    answer = (await db.execute(
        select(Answer).join(Question, Question.id == Answer.question_id).where(
            Answer.id == answer_id, Question.interview_id == interview_id
        )
    )).scalar_one_or_none()
    if answer is None:
        raise NotFoundError("Answer not found")
    question = await db.get(Question, answer.question_id)
    competency = payload.competency or (question.competency if question else None) or "General"

    existing = (await db.execute(
        select(CompetencyEvaluation).where(
            CompetencyEvaluation.answer_id == answer_id,
            CompetencyEvaluation.competency == competency,
        )
    )).scalar_one_or_none()
    if existing is not None:
        return _response(existing)

    assessment = await CompetencyEvaluationAgent(llm).evaluate(
        competency=competency,
        question=question.question if question else "",
        answer=answer.answer,
    )
    row = CompetencyEvaluation(
        user_id=user.id,
        interview_id=interview_id,
        question_id=answer.question_id,
        answer_id=answer.id,
        competency=assessment.competency or competency,
        score=assessment.score,
        confidence=assessment.confidence,
        evidence=[item.model_dump() for item in assessment.evidence],
        missing_evidence=assessment.missing_evidence,
        recommendation=assessment.recommendation,
        prompt_id="competency_evaluation",
        prompt_version=1,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _response(row)


def _response(row: CompetencyEvaluation) -> CompetencyEvaluationResponse:
    return CompetencyEvaluationResponse(
        id=row.id,
        competency=row.competency,
        score=row.score,
        confidence=row.confidence,
        evidence=row.evidence or [],
        missing_evidence=row.missing_evidence or [],
        recommendation=row.recommendation,
    )