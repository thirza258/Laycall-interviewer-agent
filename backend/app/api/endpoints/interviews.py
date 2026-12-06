"""Interview creation, configuration, history, lifecycle and reports."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.core.security.audit import record_audit
from app.core.security.deps import client_meta, get_current_user, require_verified_user
from app.core.security.permissions import get_interview_for_user, get_resume_for_user
from app.db.models.answer import Answer
from app.db.models.competency import CompetencyEvaluation
from app.db.models.evaluation import Evaluation
from app.db.models.identity import User
from app.db.models.interview import Interview, InterviewStatus, InterviewType
from app.db.models.interview_report import InterviewReport
from app.db.models.interview_spec import InterviewSpec
from app.db.models.job_description import JobDescription
from app.db.models.question import Question
from app.db.models.resume import Resume
from app.db.session import get_db
from app.llm.client import OpenRouterClient, get_openrouter_client
from app.schemas.interview import (
    DashboardStats,
    InterviewCreate,
    InterviewDetailResponse,
    InterviewListResponse,
    InterviewResponse,
    InterviewStatusUpdate,
    InterviewSummary,
    InterviewUpdate,
    JobDescriptionResponse,
)
from app.schemas.interview_result import InterviewResultsResponse
from app.schemas.question import QuestionResponse
from app.services.interview_finalization import InterviewFinalizationService
from app.services.interview_lifecycle import transition_interview
from app.domains.billing.service import SubscriptionService
from app.services.interview_orchestration import InterviewOrchestrationService

router = APIRouter(prefix="/api/v1/interviews", tags=["interviews"])
logger = logging.getLogger(__name__)

EDITABLE_STATUSES = {
    InterviewStatus.DRAFT.value,
    InterviewStatus.PREPARING.value,
    InterviewStatus.IN_PROGRESS.value,
}
FINAL_STATUSES = {
    InterviewStatus.COMPLETED.value,
    InterviewStatus.EVALUATED.value,
    InterviewStatus.ARCHIVED.value,
    InterviewStatus.CANCELLED.value,
}


def _summary(
    interview: Interview,
    *,
    question_count: int = 0,
    answered_count: int = 0,
    overall_score: float | None = None,
    has_report: bool = False,
) -> InterviewSummary:
    return InterviewSummary(
        id=interview.id,
        status=interview.status,
        interview_type=interview.interview_type or InterviewType.CANDIDATE.value,
        title=interview.title,
        company=interview.company,
        role=interview.role,
        experience_level=interview.experience_level,
        difficulty=interview.difficulty,
        created_at=interview.created_at,
        completed_at=interview.completed_at,
        question_count=question_count,
        answered_count=answered_count,
        overall_score=overall_score,
        has_report=has_report,
    )


def _report_dict(report: InterviewReport) -> dict[str, Any]:
    return {
        "overall_score": report.overall_score,
        "technical_score": report.technical_score,
        "communication_score": report.communication_score,
        "summary": report.summary,
        "strengths": report.strengths or [],
        "weaknesses": report.weaknesses or [],
        "recommendations": report.recommendations or [],
        "competencies": report.competency_profile or [],
        "generated_at": report.generated_at.isoformat() if report.generated_at else None,
    }


async def _counts(db: AsyncSession, interview_ids: list[int]) -> dict[int, tuple[int, int]]:
    if not interview_ids:
        return {}
    totals = dict((await db.execute(
        select(Question.interview_id, func.count(Question.id))
        .where(Question.interview_id.in_(interview_ids))
        .group_by(Question.interview_id)
    )).all())
    answered = dict((await db.execute(
        select(Question.interview_id, func.count(func.distinct(Answer.question_id)))
        .join(Answer, Answer.question_id == Question.id)
        .where(Question.interview_id.in_(interview_ids))
        .group_by(Question.interview_id)
    )).all())
    return {iid: (int(totals.get(iid, 0)), int(answered.get(iid, 0))) for iid in interview_ids}


async def _reports(db: AsyncSession, interview_ids: list[int]) -> dict[int, InterviewReport]:
    if not interview_ids:
        return {}
    rows = (await db.execute(
        select(InterviewReport).where(InterviewReport.interview_id.in_(interview_ids))
    )).scalars().all()
    return {row.interview_id: row for row in rows}


@router.post("", response_model=InterviewResponse, status_code=status.HTTP_201_CREATED,
             summary="Create a new interview session")
async def create_interview(
    payload: InterviewCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_verified_user),
) -> InterviewResponse:
    subscriptions = SubscriptionService(db)
    await subscriptions.check_feature(user.id, "interviews")
    await subscriptions.check_quota(user.id, "interviews_per_month")

    resume: Resume | None = None
    if payload.resume_id is not None:
        resume = await get_resume_for_user(db, payload.resume_id, user, request=request)

    interview_type = payload.interview_type or InterviewType.CANDIDATE.value
    if interview_type not in {item.value for item in InterviewType}:
        raise HTTPException(status_code=422, detail="Unsupported interview type.")

    new_interview = Interview(
        user_id=user.id,
        status=InterviewStatus.PREPARING.value,
        interview_type=interview_type,
        title=payload.title,
        company=payload.company,
        role=payload.role,
        experience_level=payload.experience_level,
        difficulty=payload.difficulty,
        language=payload.language or "en",
        duration_minutes=payload.duration_minutes,
        target_competencies=payload.target_competencies or [],
        config=payload.model_dump(exclude_none=True),
    )
    db.add(new_interview)
    await db.flush()

    new_job_desc = JobDescription(interview_id=new_interview.id, raw_text=payload.job_description)
    db.add(new_job_desc)

    if resume is not None:
        db.add(Resume(
            user_id=user.id,
            interview_id=new_interview.id,
            file_path=resume.file_path,
            raw_text=resume.raw_text,
            filename=resume.filename,
            content_type=resume.content_type,
            size_bytes=resume.size_bytes,
            sha256=resume.sha256,
            is_primary=False,
        ))

    ip, ua = client_meta(request)
    await record_audit(db, action="interview.created", user_id=user.id,
                       resource_type="interview", resource_id=new_interview.id,
                       ip_address=ip, user_agent=ua,
                       meta={"interview_type": interview_type})
    await db.commit()
    await db.refresh(new_interview)
    await db.refresh(new_job_desc)

    logger.info("Interview %s created for user %s", new_interview.id, user.id)
    return InterviewResponse(
        id=new_interview.id,
        status=new_interview.status,
        created_at=new_interview.created_at,
        interview_type=new_interview.interview_type,
        title=new_interview.title,
        company=new_interview.company,
        role=new_interview.role,
        experience_level=new_interview.experience_level,
        difficulty=new_interview.difficulty,
        language=new_interview.language,
        duration_minutes=new_interview.duration_minutes,
        target_competencies=new_interview.target_competencies or [],
        job_description=JobDescriptionResponse.model_validate(new_job_desc),
    )


@router.get("", response_model=InterviewListResponse)
async def list_interviews(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    interview_type: str | None = Query(None, max_length=30),
    status_filter: str | None = Query(None, alias="status", max_length=30),
    search: str | None = Query(None, max_length=200),
    sort: str = Query("created_desc", pattern="^(created_desc|created_asc|completed_desc|score_desc)$"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Interview).where(Interview.user_id == user.id)
    count_stmt = select(func.count(Interview.id)).where(Interview.user_id == user.id)
    if interview_type:
        stmt = stmt.where(Interview.interview_type == interview_type)
        count_stmt = count_stmt.where(Interview.interview_type == interview_type)
    if status_filter:
        stmt = stmt.where(Interview.status == status_filter)
        count_stmt = count_stmt.where(Interview.status == status_filter)
    if search:
        pattern = f"%{search}%"
        search_conditions = [
            Interview.title.ilike(pattern),
            Interview.role.ilike(pattern),
            Interview.company.ilike(pattern),
        ]
        matching_jd = select(JobDescription.interview_id).where(JobDescription.raw_text.ilike(pattern))
        search_conditions.append(Interview.id.in_(matching_jd))
        stmt = stmt.where(or_(*search_conditions))
        count_stmt = count_stmt.where(or_(*search_conditions))

    total = (await db.execute(count_stmt)).scalar_one()
    if sort == "created_asc":
        stmt = stmt.order_by(Interview.created_at.asc())
    elif sort == "completed_desc":
        stmt = stmt.order_by(Interview.completed_at.desc(), Interview.created_at.desc())
    elif sort == "score_desc":
        stmt = stmt.outerjoin(InterviewReport, InterviewReport.interview_id == Interview.id).order_by(
            InterviewReport.overall_score.desc(), Interview.created_at.desc()
        )
    else:
        stmt = stmt.order_by(Interview.created_at.desc())

    rows = (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).scalars().all()
    ids = [row.id for row in rows]
    counts = await _counts(db, ids)
    reports = await _reports(db, ids)
    items = [
        _summary(
            row,
            question_count=counts.get(row.id, (0, 0))[0],
            answered_count=counts.get(row.id, (0, 0))[1],
            overall_score=reports.get(row.id).overall_score if reports.get(row.id) else None,
            has_report=row.id in reports,
        )
        for row in rows
    ]
    return InterviewListResponse(items=items, total=int(total), page=page, page_size=page_size)


@router.get("/dashboard", response_model=DashboardStats)
async def dashboard(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    total = (await db.execute(
        select(func.count(Interview.id)).where(Interview.user_id == user.id)
    )).scalar_one()
    completed = (await db.execute(
        select(func.count(Interview.id)).where(
            Interview.user_id == user.id,
            Interview.status.in_([InterviewStatus.COMPLETED.value, InterviewStatus.EVALUATED.value]),
        )
    )).scalar_one()
    in_progress = (await db.execute(
        select(func.count(Interview.id)).where(
            Interview.user_id == user.id,
            Interview.status.in_([InterviewStatus.IN_PROGRESS.value, InterviewStatus.PREPARING.value]),
        )
    )).scalar_one()
    average = (await db.execute(
        select(func.avg(InterviewReport.overall_score)).where(InterviewReport.user_id == user.id)
    )).scalar_one()

    recent_rows = (await db.execute(
        select(Interview).where(Interview.user_id == user.id)
        .order_by(Interview.created_at.desc()).limit(5)
    )).scalars().all()
    report_rows = (await db.execute(
        select(InterviewReport).where(InterviewReport.user_id == user.id)
        .order_by(InterviewReport.generated_at.desc()).limit(5)
    )).scalars().all()
    report_ids = [report.interview_id for report in report_rows]
    report_interviews = {}
    if report_ids:
        report_interviews = {
            row.id: row for row in (await db.execute(
                select(Interview).where(Interview.id.in_(report_ids))
            )).scalars().all()
        }

    all_ids = [row.id for row in recent_rows]
    counts = await _counts(db, all_ids)
    recent = [
        _summary(row, question_count=counts.get(row.id, (0, 0))[0],
                 answered_count=counts.get(row.id, (0, 0))[1])
        for row in recent_rows
    ]
    recent_reports = [
        _summary(
            report_interviews[report.interview_id],
            overall_score=report.overall_score,
            has_report=True,
        )
        for report in report_rows if report.interview_id in report_interviews
    ]
    return DashboardStats(
        total_interviews=int(total),
        completed_interviews=int(completed),
        in_progress_interviews=int(in_progress),
        average_score=round(float(average), 1) if average is not None else None,
        recent=recent,
        recent_reports=recent_reports,
    )


@router.get("/{interview_id}", response_model=InterviewDetailResponse)
async def get_interview(interview_id: int, request: Request, db: AsyncSession = Depends(get_db),
                        user: User = Depends(get_current_user)):
    interview = await get_interview_for_user(db, interview_id, user, request=request)
    jd = (await db.execute(
        select(JobDescription).where(JobDescription.interview_id == interview.id)
        .order_by(JobDescription.id.desc()).limit(1)
    )).scalar_one_or_none()
    counts = (await _counts(db, [interview.id])).get(interview.id, (0, 0))
    report = (await _reports(db, [interview.id])).get(interview.id)
    return InterviewDetailResponse(
        **_summary(interview, question_count=counts[0], answered_count=counts[1],
                   overall_score=report.overall_score if report else None,
                   has_report=report is not None).model_dump(),
        language=interview.language,
        duration_minutes=interview.duration_minutes,
        target_competencies=interview.target_competencies or [],
        job_description=JobDescriptionResponse.model_validate(jd) if jd else None,
        evaluation_status=interview.evaluation_status,
        report=_report_dict(report) if report else None,
    )


@router.patch("/{interview_id}", response_model=InterviewResponse)
async def update_interview(interview_id: int, payload: InterviewUpdate, request: Request,
                           db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_verified_user)):
    interview = await get_interview_for_user(db, interview_id, user, request=request)
    if interview.status not in EDITABLE_STATUSES:
        raise ConflictError("This interview can no longer be edited.")
    data = payload.model_dump(exclude_unset=True, exclude_none=True)
    config = data.pop("config", None)
    for field, value in data.items():
        setattr(interview, field, value)
    if config is not None:
        interview.config = {**(interview.config or {}), **config}
    interview.version += 1
    await record_audit(db, action="interview.updated", user_id=user.id, resource_type="interview",
                       resource_id=interview.id, meta={"fields": sorted(data)})
    await db.commit()
    await db.refresh(interview)
    jd = (await db.execute(
        select(JobDescription).where(JobDescription.interview_id == interview.id)
        .order_by(JobDescription.id.desc()).limit(1)
    )).scalar_one_or_none()
    return InterviewResponse(
        id=interview.id, status=interview.status, created_at=interview.created_at,
        interview_type=interview.interview_type, title=interview.title, company=interview.company,
        role=interview.role, experience_level=interview.experience_level, difficulty=interview.difficulty,
        language=interview.language, duration_minutes=interview.duration_minutes,
        target_competencies=interview.target_competencies or [],
        job_description=JobDescriptionResponse.model_validate(jd) if jd else None,
    )


@router.post("/{interview_id}/status", response_model=InterviewSummary)
async def update_status(interview_id: int, payload: InterviewStatusUpdate, request: Request,
                        db: AsyncSession = Depends(get_db),
                        user: User = Depends(require_verified_user)):
    interview = await get_interview_for_user(db, interview_id, user, request=request)
    try:
        await transition_interview(db, interview, payload.status)
    except ConflictError:
        raise
    await record_audit(db, action="interview.status_changed", user_id=user.id,
                       resource_type="interview", resource_id=interview.id,
                       meta={"status": payload.status})
    await db.commit()
    return _summary(interview)


@router.delete("/{interview_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_interview(interview_id: int, request: Request, db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_verified_user)):
    interview = await get_interview_for_user(db, interview_id, user, request=request)
    await record_audit(db, action="interview.deleted", user_id=user.id, resource_type="interview",
                       resource_id=interview.id)
    await db.delete(interview)
    await db.commit()


@router.get("/{interview_id}/question", response_model=QuestionResponse,
            summary="Get next interview question")
async def get_next_question(
    interview_id: int,
    request: Request,
    last_question_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_verified_user),
    llm_client: OpenRouterClient = Depends(get_openrouter_client),
) -> QuestionResponse:
    interview = await get_interview_for_user(db, interview_id, user, request=request)

    last_q = None
    if last_question_id is not None:
        last_q = (await db.execute(select(Question).where(
            Question.id == last_question_id,
            Question.interview_id == interview_id,
        ))).scalar_one_or_none()
        if last_q is None:
            raise NotFoundError("Last question ID not found in this interview")

    orchestration = InterviewOrchestrationService(db, llm_client)
    if (await orchestration.count_questions(interview_id) == 0
            and await orchestration.can_generate(interview_id)):
        if orchestration.is_generating(interview_id):
            raise HTTPException(status_code=409, detail="Your interview questions are still being prepared. Please try again in a few seconds.")
        try:
            await orchestration.generate_questions(interview_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except (asyncio.TimeoutError, TimeoutError) as exc:
            raise HTTPException(status_code=504, detail="Preparing your questions is taking longer than expected. Please try again.") from exc
        except Exception as exc:
            logger.error("Question generation retry failed for interview %s: %s", interview_id, exc, exc_info=True)
            raise HTTPException(status_code=503, detail="Could not reach the interview model. Please try again in a moment.") from exc

    stmt = select(Question).where(Question.interview_id == interview_id).order_by(Question.sequence)
    if last_q is not None:
        stmt = stmt.where(Question.sequence > last_q.sequence)
    next_question = (await db.execute(stmt.limit(1))).scalar_one_or_none()
    if not next_question:
        raise HTTPException(status_code=404, detail="No more questions available for this interview")

    next_question.asked_at = datetime.now(timezone.utc)
    if interview.status == InterviewStatus.PREPARING.value:
        interview.status = InterviewStatus.IN_PROGRESS.value
        interview.started_at = interview.started_at or datetime.now(timezone.utc)
    await db.commit()

    return QuestionResponse(
        question_id=next_question.id,
        question=next_question.question,
        difficulty=next_question.difficulty,
        competency=next_question.competency,
        is_follow_up=next_question.is_follow_up,
        rationale=next_question.rationale,
    )


@router.get("/{interview_id}/questions", response_model=dict)
async def list_questions(interview_id: int, request: Request, db: AsyncSession = Depends(get_db),
                         user: User = Depends(get_current_user)):
    interview = await get_interview_for_user(db, interview_id, user, request=request)
    questions = (await db.execute(
        select(Question).where(Question.interview_id == interview_id).order_by(Question.sequence)
    )).scalars().all()
    answer_rows = (await db.execute(
        select(Answer).join(Question, Question.id == Answer.question_id)
        .where(Question.interview_id == interview_id).order_by(Answer.id)
    )).scalars().all()
    latest_answers: dict[int, Answer] = {}
    for answer in answer_rows:
        latest_answers[answer.question_id] = answer
    evaluation_rows = (await db.execute(
        select(Evaluation).where(Evaluation.answer_id.in_([a.id for a in latest_answers.values()] or [-1]))
    )).scalars().all()
    evaluations = {row.answer_id: row for row in evaluation_rows}
    return {
        "interview_id": interview_id,
        "status": interview.status,
        "questions": [
            {
                "id": question.id,
                "question": question.question,
                "difficulty": question.difficulty,
                "competency": question.competency,
                "is_follow_up": question.is_follow_up,
                "sequence": question.sequence,
                "skipped": question.skipped_at is not None,
                "answer": (
                    {
                        "id": latest_answers[question.id].id,
                        "answer": latest_answers[question.id].answer,
                        "created_at": latest_answers[question.id].created_at,
                        "evaluation": (
                            {
                                "technical_score": evaluations[latest_answers[question.id].id].technical_score,
                                "communication_score": evaluations[latest_answers[question.id].id].communication_score,
                                "feedback": evaluations[latest_answers[question.id].id].feedback,
                            }
                            if latest_answers[question.id].id in evaluations else None
                        ),
                    }
                    if question.id in latest_answers else None
                ),
            }
            for question in questions
        ],
    }


@router.get("/{interview_id}/results", response_model=InterviewResultsResponse,
            summary="Get final interview report")
async def get_interview_results(
    interview_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    llm_client: OpenRouterClient = Depends(get_openrouter_client),
) -> InterviewResultsResponse:
    interview = await get_interview_for_user(db, interview_id, user, request=request)

    report = (await db.execute(
        select(InterviewReport).where(InterviewReport.interview_id == interview_id)
    )).scalar_one_or_none()
    assessment: dict[str, Any] | None = _report_dict(report) if report else None

    if assessment is None:
        spec = (await db.execute(
            select(InterviewSpec).where(InterviewSpec.interview_id == interview_id)
        )).scalar_one_or_none()
        assessment = spec.json_data.get("final_assessment") if spec and spec.json_data else None

    if assessment is None:
        try:
            assessment = await InterviewFinalizationService(db, llm_client).finalize_if_complete(interview_id)
        except Exception as exc:
            logger.error("Final assessment failed for interview %s: %s", interview_id, exc, exc_info=True)

    competencies = [
        {
            "competency": row.competency,
            "score": row.score,
            "confidence": row.confidence,
            "evidence": row.evidence,
            "missing_evidence": row.missing_evidence,
            "recommendation": row.recommendation,
        }
        for row in (await db.execute(
            select(CompetencyEvaluation).where(CompetencyEvaluation.interview_id == interview_id)
            .order_by(CompetencyEvaluation.id)
        )).scalars().all()
    ]

    response_data = {
        "interview_id": interview.id,
        "status": interview.status,
        "completed_at": interview.completed_at,
        **(assessment or {}),
    }
    for key in ("overall_score", "technical_score", "communication_score"):
        value = response_data.get(key)
        if isinstance(value, float):
            response_data[key] = int(round(value))
    for key in ("strengths", "weaknesses", "recommendations"):
        response_data.setdefault(key, [])
    response_data["competencies"] = competencies or response_data.get("competencies", [])
    return InterviewResultsResponse.model_validate(response_data)