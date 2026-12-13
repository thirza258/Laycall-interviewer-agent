"""Candidate answers, evaluations and interview completion."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.agents.answer_evaluator import AnswerEvaluationAgent
from app.core.errors import ConflictError, NotFoundError
from app.core.security.audit import record_audit
from app.core.security.deps import require_verified_user
from app.ai.prompts.registry import PromptService
from app.core.security.permissions import get_interview_for_user
from app.db.models.answer import Answer
from app.db.models.competency import CompetencyEvaluation
from app.db.models.evaluation import Evaluation
from app.db.models.identity import User
from app.db.models.interview import Interview, InterviewStatus
from app.db.models.question import Question
from app.db.session import get_db
from app.llm.client import OpenRouterClient, get_openrouter_client
from app.llm.exceptions import (
    OpenRouterAPIError,
    OpenRouterError,
    OpenRouterRateLimitError,
    OpenRouterTimeoutError,
)
from app.schemas.answer import AnswerCreate, AnswerResponse
from app.services.evaluation_service import EvaluationService
from app.services.interview_finalization import InterviewFinalizationService

router = APIRouter(prefix="/api/v1/interviews", tags=["answers"])
logger = logging.getLogger(__name__)

_CLOSED = {
    InterviewStatus.COMPLETED.value,
    InterviewStatus.EVALUATED.value,
    InterviewStatus.ARCHIVED.value,
    InterviewStatus.CANCELLED.value,
}


@router.post("/{interview_id}/answers", response_model=AnswerResponse,
             status_code=status.HTTP_201_CREATED, summary="Submit candidate answer")
async def submit_answer(
    interview_id: int,
    payload: AnswerCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_verified_user),
) -> AnswerResponse:
    interview = await get_interview_for_user(db, interview_id, user, request=request)
    if interview.status in _CLOSED:
        raise ConflictError("This interview is already closed")

    question = (await db.execute(select(Question).where(
        Question.id == payload.question_id,
        Question.interview_id == interview_id,
    ))).scalar_one_or_none()
    if not question:
        raise NotFoundError("Question not found or does not belong to this interview")

    if interview.status == InterviewStatus.PREPARING.value:
        interview.status = InterviewStatus.IN_PROGRESS.value
        interview.started_at = interview.started_at or datetime.now(timezone.utc)

    new_answer = Answer(
        user_id=user.id,
        question_id=payload.question_id,
        answer=payload.answer,
        source=getattr(payload, "source", "text") or "text",
    )
    db.add(new_answer)
    await record_audit(db, action="answer.submitted", user_id=user.id, resource_type="answer",
                       resource_id=payload.question_id)
    await db.commit()
    await db.refresh(new_answer)
    logger.info("Answer submitted: id=%s question=%s", new_answer.id, payload.question_id)
    return AnswerResponse.model_validate(new_answer)


@router.post("/{interview_id}/questions/{question_id}/skip", status_code=status.HTTP_204_NO_CONTENT)
async def skip_question(interview_id: int, question_id: int, request: Request,
                        db: AsyncSession = Depends(get_db),
                        user: User = Depends(require_verified_user)):
    interview = await get_interview_for_user(db, interview_id, user, request=request)
    if interview.status in _CLOSED:
        raise ConflictError("This interview is already closed")
    question = (await db.execute(select(Question).where(
        Question.id == question_id, Question.interview_id == interview_id
    ))).scalar_one_or_none()
    if question is None:
        raise NotFoundError("Question not found")
    question.skipped_at = datetime.now(timezone.utc)
    await record_audit(db, action="question.skipped", user_id=user.id, resource_type="question",
                       resource_id=question_id)
    await db.commit()


@router.post("/{interview_id}/end", status_code=status.HTTP_200_OK)
async def end_interview(interview_id: int, request: Request, db: AsyncSession = Depends(get_db),
                        user: User = Depends(require_verified_user),
                        llm_client: OpenRouterClient = Depends(get_openrouter_client)):
    interview = await get_interview_for_user(db, interview_id, user, request=request)
    if interview.status in _CLOSED:
        return {"id": interview.id, "status": interview.status}
    interview.status = InterviewStatus.COMPLETED.value
    interview.completed_at = datetime.now(timezone.utc)
    interview.config = {**(interview.config or {}), "ended_early": True}
    interview.version += 1
    await record_audit(db, action="interview.ended_early", user_id=user.id,
                       resource_type="interview", resource_id=interview.id)
    await db.commit()
    try:
        await InterviewFinalizationService(db, llm_client).finalize_if_complete(interview_id)
    except Exception as exc:
        logger.warning("Could not finalize ended interview %s: %s", interview_id, exc)
    return {"id": interview.id, "status": interview.status}


@router.post("/{interview_id}/answers/{answer_id}/evaluate", response_model=dict,
             summary="Evaluate candidate answer")
async def evaluate_answer(
    interview_id: int,
    answer_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_verified_user),
    llm_client: OpenRouterClient = Depends(get_openrouter_client),
):
    await get_interview_for_user(db, interview_id, user, request=request)
    result = await db.execute(
        select(Answer)
        .join(Answer.question)
        .options(
            joinedload(Answer.evaluation),
            joinedload(Answer.question).joinedload(Question.interview).joinedload(Interview.job_descriptions),
        )
        .where(Answer.id == answer_id, Question.interview_id == interview_id)
    )
    answer = result.unique().scalar_one_or_none()
    if not answer:
        raise NotFoundError("Answer not found")

    if answer.evaluation is not None:
        return await _evaluation_response(interview_id, answer.evaluation, db, llm_client)

    resolved_prompt = await PromptService(db).get_active("answer_evaluation")
    agent = AnswerEvaluationAgent(
        llm_client, resolved_prompt.system_instructions, resolved_prompt.version
    )
    try:
        evaluation = await agent.evaluate(
            question_text=answer.question.question,
            answer_text=answer.answer,
            context={
                "job_description": answer.question.interview.job_descriptions[0].raw_text[:500]
                if answer.question.interview.job_descriptions else None
            },
        )
    except OpenRouterRateLimitError as exc:
        logger.warning("Rate limited while evaluating answer %s: %s", answer_id, exc)
        raise HTTPException(status_code=429, detail="The model is rate limited right now. Please wait a moment and try again.") from exc
    except (OpenRouterTimeoutError, OpenRouterAPIError) as exc:
        logger.error("Could not reach the model while evaluating answer %s: %s", answer_id, exc)
        raise HTTPException(status_code=503, detail="Could not reach the evaluation model. Your answer was saved — please try again.") from exc
    except OpenRouterError as exc:
        logger.error("Unusable model response while evaluating answer %s: %s", answer_id, exc)
        raise HTTPException(status_code=502, detail="The evaluation model returned an unusable response. Your answer was saved — please try again.") from exc
    except Exception as exc:
        logger.error("LLM evaluation failed for answer %s: %s", answer_id, exc, exc_info=True)
        raise HTTPException(status_code=502, detail="Evaluation service temporarily unavailable") from exc

    try:
        saved_eval = await EvaluationService(db).save_evaluation(
            answer_id, evaluation, user_id=user.id,
            prompt_id=resolved_prompt.prompt_id,
            prompt_version=resolved_prompt.version,
        )
    except ValueError as exc:
        raise ConflictError(str(exc)) from exc

    # Evidence-grounded competency records are stored alongside the legacy
    # per-answer score so performance analytics can use them.
    evidence_items = getattr(evaluation, "evidence", None)
    evidence_items = (
        [item.model_dump() if hasattr(item, "model_dump") else item for item in evidence_items]
        if isinstance(evidence_items, list) else []
    )
    missing_items = getattr(evaluation, "missing_evidence", None)
    missing_items = [str(item) for item in missing_items] if isinstance(missing_items, list) else []
    confidence = getattr(evaluation, "confidence", None)
    confidence = float(confidence) if isinstance(confidence, (int, float)) else 0.6
    recommendation = getattr(evaluation, "recommendation", None)
    if evidence_items or evaluation.feedback:
        db.add(CompetencyEvaluation(
            user_id=user.id,
            interview_id=interview_id,
            question_id=answer.question_id,
            answer_id=answer.id,
            competency=(answer.question.competency or "General"),
            score=max(1, min(5, round(evaluation.technical_score / 2))),
            confidence=confidence,
            evidence=evidence_items,
            missing_evidence=missing_items,
            recommendation=recommendation if isinstance(recommendation, str) else None,
            prompt_id=resolved_prompt.prompt_id,
            prompt_version=resolved_prompt.version,
        ))
        await db.commit()

    return await _evaluation_response(interview_id, saved_eval, db, llm_client)


@router.get("/{interview_id}/evaluations", response_model=dict)
async def list_evaluations(interview_id: int, request: Request, db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_verified_user)):
    await get_interview_for_user(db, interview_id, user, request=request)
    rows = (await db.execute(
        select(CompetencyEvaluation)
        .where(CompetencyEvaluation.interview_id == interview_id)
        .order_by(CompetencyEvaluation.id)
    )).scalars().all()
    return {
        "interview_id": interview_id,
        "evaluations": [
            {
                "id": row.id,
                "competency": row.competency,
                "score": row.score,
                "confidence": row.confidence,
                "evidence": row.evidence,
                "missing_evidence": row.missing_evidence,
                "recommendation": row.recommendation,
                "question_id": row.question_id,
                "answer_id": row.answer_id,
            }
            for row in rows
        ],
    }


async def _evaluation_response(
    interview_id: int,
    saved_eval: Evaluation,
    db: AsyncSession,
    llm_client: OpenRouterClient,
) -> dict:
    try:
        await InterviewFinalizationService(db, llm_client).finalize_if_complete(interview_id)
    except Exception as exc:
        logger.error("Final assessment failed for interview %s: %s", interview_id, exc, exc_info=True)

    return {
        "status": "success",
        "evaluation": {
            "technical_score": saved_eval.technical_score,
            "communication_score": saved_eval.communication_score,
            "feedback": saved_eval.feedback,
            "confidence": saved_eval.confidence,
            "evidence": saved_eval.evidence or [],
            "missing_evidence": saved_eval.missing_evidence or [],
            "recommendation": saved_eval.recommendation,
        },
    }