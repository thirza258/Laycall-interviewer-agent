"""Background job handlers.

Handlers receive a database session and the persisted job payload. They must
be idempotent: a retry after a partial failure may run the same payload again.
"""
from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.job import Job

logger = logging.getLogger(__name__)


async def generate_interview_questions(db: AsyncSession, payload: dict, job: Job) -> dict:
    from app.llm.client import get_openrouter_client
    from app.services.interview_orchestration import InterviewOrchestrationService

    interview_id = int(payload["interview_id"])
    job.progress = 10
    await db.commit()
    count = await InterviewOrchestrationService(db, get_openrouter_client()).generate_questions(interview_id)
    return {"interview_id": interview_id, "questions_generated": count}


async def finalize_interview(db: AsyncSession, payload: dict, job: Job) -> dict:
    from app.llm.client import get_openrouter_client
    from app.services.interview_finalization import InterviewFinalizationService

    interview_id = int(payload["interview_id"])
    assessment = await InterviewFinalizationService(db, get_openrouter_client()).finalize_if_complete(interview_id)
    return {"interview_id": interview_id, "finalized": assessment is not None}


async def generate_coaching_plan(db: AsyncSession, payload: dict, job: Job) -> dict:
    from app.domains.coaching.service import CoachingService

    plan = await CoachingService(db).generate_plan(
        user_id=job.user_id,
        interview_id=payload.get("interview_id"),
    )
    return {"plan_id": plan.id}


async def generate_roadmap(db: AsyncSession, payload: dict, job: Job) -> dict:
    from app.domains.career.service import CareerService

    roadmap = await CareerService(db).generate_roadmap(
        user_id=job.user_id,
        payload=payload,
    )
    return {"roadmap_id": roadmap.id}


async def evaluate_coding_submission(db: AsyncSession, payload: dict, job: Job) -> dict:
    from app.domains.coding.service import CodingService

    result = await CodingService(db).evaluate_submission(
        user_id=job.user_id,
        session_id=payload["session_id"],
        submission_id=payload["submission_id"],
    )
    return {"submission_id": payload["submission_id"], "score": result.get("overall_score")}


async def analyze_system_design(db: AsyncSession, payload: dict, job: Job) -> dict:
    from app.domains.system_design.service import SystemDesignService

    analysis = await SystemDesignService(db).analyze(
        user_id=job.user_id,
        session_id=payload["session_id"],
    )
    return {"session_id": payload["session_id"], "score": analysis.get("score")}


async def evaluate_assessment(db: AsyncSession, payload: dict, job: Job) -> dict:
    from app.domains.assessments.service import AssessmentService

    result = await AssessmentService(db).finalize(
        user_id=job.user_id, assessment_id=payload["assessment_id"]
    )
    return {"assessment_id": payload["assessment_id"], "score": result.get("score")}


HANDLERS = {
    "interview.generate_questions": generate_interview_questions,
    "interview.finalize": finalize_interview,
    "coaching.generate_plan": generate_coaching_plan,
    "roadmap.generate": generate_roadmap,
    "coding.evaluate": evaluate_coding_submission,
    "system_design.analyze": analyze_system_design,
    "assessment.evaluate": evaluate_assessment,
}