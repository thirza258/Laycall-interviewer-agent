import logging
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.final_review_agent import FinalReviewAgent
from app.ai.prompts.registry import PromptService
from app.db.models.answer import Answer
from app.db.models.competency import CompetencyEvaluation
from app.db.models.evaluation import Evaluation
from app.db.models.interview import Interview
from app.db.models.interview_report import InterviewReport
from app.db.models.interview_spec import InterviewSpec
from app.db.models.question import Question
from app.llm.client import OpenRouterClient
from app.services.interview_completion_service import InterviewCompletionService
from app.services.interview_spec_service import InterviewSpecService

logger = logging.getLogger(__name__)


class InterviewFinalizationService:
    """Turns a fully evaluated interview into its final assessment.

    The final review agent previously had no caller, so `/results` answered
    with empty scores no matter how many questions were answered.
    """

    def __init__(self, db: AsyncSession, llm_client: OpenRouterClient):
        self.db = db
        self.llm_client = llm_client
        self.completion_service = InterviewCompletionService(db)
        self.spec_service = InterviewSpecService(db)

    async def finalize_if_complete(self, interview_id: int) -> dict | None:
        """Store a report once the latest answer to every question is evaluated.

        Returns the assessment (existing or newly generated), or None while the
        interview is still in progress. Idempotent: a stored assessment is
        returned as-is instead of being regenerated.
        """
        existing = await self._stored_assessment(interview_id)
        if existing:
            await self._ensure_report_from_dict(interview_id, existing)
            await self.completion_service.check_and_update(interview_id)
            return existing

        questions, answers, evaluations = await self._evaluated_answers(interview_id)
        total_questions = (await self.db.execute(
            select(func.count(Question.id)).where(Question.interview_id == interview_id)
        )).scalar_one()
        if not total_questions or len(questions) != total_questions:
            logger.debug(
                f"Interview {interview_id} not finalized: "
                f"{len(questions)}/{total_questions} latest answers evaluated"
            )
            return None

        resolved_prompt = await PromptService(self.db).get_active("report_generation")
        agent = FinalReviewAgent(
            self.llm_client, resolved_prompt.system_instructions, resolved_prompt.version
        )
        assessment = await agent.generate_assessment(
            questions=questions,
            answers=answers,
            evaluations=evaluations,
            job_context=await self._job_context(interview_id),
        )
        stored = await self.spec_service.save_final_assessment(interview_id, assessment)
        await self._save_report(interview_id, assessment, resolved_prompt.version)
        # A failed review must leave the interview available for retries.
        await self.completion_service.check_and_update(interview_id)
        logger.info(
            f"Final assessment stored for interview {interview_id} "
            f"(overall={assessment.overall_score})"
        )
        return stored["final_assessment"]

    async def _save_report(self, interview_id: int, assessment, prompt_version: int = 1) -> None:
        """Mirror the assessment into the normalized report plus competency profile."""
        interview = await self.db.get(Interview, interview_id)
        competency_rows = (await self.db.execute(
            select(CompetencyEvaluation).where(CompetencyEvaluation.interview_id == interview_id)
        )).scalars().all()
        profile: list[dict] = []
        grouped: dict[str, list[CompetencyEvaluation]] = {}
        for row in competency_rows:
            grouped.setdefault(row.competency, []).append(row)
        for competency, rows in grouped.items():
            profile.append({
                "competency": competency,
                "score": round(sum(item.score for item in rows) / len(rows), 2),
                "confidence": round(sum(item.confidence for item in rows) / len(rows), 2),
                "observations": len(rows),
                "missing_evidence": [text for item in rows for text in (item.missing_evidence or [])][:10],
                "recommendation": next(
                    (item.recommendation for item in reversed(rows) if item.recommendation), None
                ),
            })

        report = (await self.db.execute(
            select(InterviewReport).where(InterviewReport.interview_id == interview_id)
        )).scalar_one_or_none()
        values = {
            "user_id": interview.user_id if interview else None,
            "overall_score": float(assessment.overall_score),
            "technical_score": float(assessment.technical_score),
            "communication_score": float(assessment.communication_score),
            "summary": "; ".join(assessment.recommendations[:3])[:1500] or None,
            "strengths": list(assessment.strengths),
            "weaknesses": list(assessment.weaknesses),
            "recommendations": list(assessment.recommendations),
            "competency_profile": profile,
            "prompt_id": "report_generation",
            "prompt_version": prompt_version,
            "generated_at": datetime.now(timezone.utc),
        }
        if report is None:
            self.db.add(InterviewReport(interview_id=interview_id, **values))
        else:
            for key, value in values.items():
                setattr(report, key, value)
        if interview is not None:
            interview.evaluation_status = "completed"
            interview.evaluated_at = interview.evaluated_at or datetime.now(timezone.utc)
        await self.db.commit()
        if interview is not None and interview.user_id:
            from app.services.notifications import dispatch_push, notify

            notification = await notify(
                self.db, user_id=interview.user_id, type="evaluation_complete",
                title="Your interview report is ready",
                body="Open Laycall to review your scores, evidence and next steps.",
                data={"interview_id": interview.id}, sensitive=True,
            )
            await self.db.commit()
            await dispatch_push(self.db, notification)

    async def _ensure_report_from_dict(self, interview_id: int, assessment: dict) -> None:
        existing = (await self.db.execute(
            select(InterviewReport).where(InterviewReport.interview_id == interview_id)
        )).scalar_one_or_none()
        if existing is not None:
            return
        interview = await self.db.get(Interview, interview_id)
        self.db.add(InterviewReport(
            interview_id=interview_id,
            user_id=interview.user_id if interview else None,
            overall_score=float(assessment.get("overall_score") or 0),
            technical_score=float(assessment.get("technical_score") or 0),
            communication_score=float(assessment.get("communication_score") or 0),
            summary=None,
            strengths=list(assessment.get("strengths") or []),
            weaknesses=list(assessment.get("weaknesses") or []),
            recommendations=list(assessment.get("recommendations") or []),
            competency_profile=list(assessment.get("competencies") or []),
            prompt_id="report_generation",
            prompt_version=1,
        ))
        if interview is not None:
            interview.evaluation_status = "completed"
            interview.evaluated_at = interview.evaluated_at or datetime.now(timezone.utc)
        await self.db.commit()
        if interview is not None and interview.user_id:
            from app.services.notifications import dispatch_push, notify

            notification = await notify(
                self.db, user_id=interview.user_id, type="evaluation_complete",
                title="Your interview report is ready",
                body="Open Laycall to review your scores, evidence and next steps.",
                data={"interview_id": interview.id}, sensitive=True,
            )
            await self.db.commit()
            await dispatch_push(self.db, notification)

    async def _evaluated_answers(
        self, interview_id: int
    ) -> tuple[list[dict], list[dict], list[dict]]:
        """Question/answer/evaluation triples, aligned by construction.

        The final review agent zips the three lists together, so they have to
        line up. One inner join ordered by sequence guarantees that: an answer
        without an evaluation drops out of all three lists at once instead of
        shifting the others.
        """
        # Select the latest submitted answer before joining evaluations. An
        # unevaluated revision must not silently fall back to an older score.
        latest_answers = (
            select(func.max(Answer.id).label("answer_id"))
            .join(Question, Question.id == Answer.question_id)
            .where(Question.interview_id == interview_id)
            .group_by(Answer.question_id)
            .subquery()
        )
        stmt = (
            select(Question, Answer, Evaluation)
            .join(Answer, Answer.question_id == Question.id)
            .join(latest_answers, latest_answers.c.answer_id == Answer.id)
            .join(Evaluation, Evaluation.answer_id == Answer.id)
            .where(Question.interview_id == interview_id)
            .order_by(Question.sequence, Answer.id)
        )
        rows = (await self.db.execute(stmt)).all()

        questions = [
            {"question": q.question, "type": q.question_type, "difficulty": q.difficulty}
            for q, _, _ in rows
        ]
        answers = [{"answer": a.answer} for _, a, _ in rows]
        evaluations = [
            {
                "technical_score": e.technical_score,
                "communication_score": e.communication_score,
                "feedback": e.feedback,
            }
            for _, _, e in rows
        ]
        return questions, answers, evaluations

    async def _job_context(self, interview_id: int) -> dict | None:
        """The stored interview spec, which carries the target role and skills."""
        spec = await self._spec(interview_id)
        if not spec or not spec.json_data:
            return None
        return spec.json_data.get("final_spec")

    async def _stored_assessment(self, interview_id: int) -> dict | None:
        spec = await self._spec(interview_id)
        if not spec or not spec.json_data:
            return None
        return spec.json_data.get("final_assessment")

    async def _spec(self, interview_id: int) -> InterviewSpec | None:
        result = await self.db.execute(
            select(InterviewSpec).where(InterviewSpec.interview_id == interview_id)
        )
        return result.scalar_one_or_none()
