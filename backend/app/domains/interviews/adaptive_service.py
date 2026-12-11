"""Adaptive interview question selection and competency coverage."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.adaptive_interviewer import AdaptiveInterviewerAgent
from app.core.errors import ConflictError, NotFoundError
from app.db.models.answer import Answer
from app.db.models.competency import CompetencyEvaluation
from app.db.models.evaluation import Evaluation
from app.db.models.interview import Interview, InterviewStatus
from app.db.models.interview_spec import InterviewSpec
from app.db.models.job_description import JobDescription
from app.db.models.question import Question
from app.llm.client import OpenRouterClient

logger = logging.getLogger(__name__)


class AdaptiveInterviewService:
    def __init__(self, db: AsyncSession, llm_client: OpenRouterClient):
        self.db = db
        self.llm = llm_client

    async def _job_context(self, interview: Interview) -> str:
        jd = (await self.db.execute(
            select(JobDescription).where(JobDescription.interview_id == interview.id)
            .order_by(JobDescription.id.desc()).limit(1)
        )).scalar_one_or_none()
        parts = [
            f"Role: {interview.role or interview.title or 'unspecified'}",
            f"Level: {interview.experience_level or 'unspecified'}",
            f"Target competencies: {', '.join(interview.target_competencies or []) or 'inferred from the job description'}",
            (jd.raw_text if jd else "")[:3000],
        ]
        return "\n".join(part for part in parts if part)

    async def _competencies(self, interview: Interview) -> list[str]:
        values = list(interview.target_competencies or [])
        spec = (await self.db.execute(
            select(InterviewSpec).where(InterviewSpec.interview_id == interview.id)
        )).scalar_one_or_none()
        final_spec = (spec.json_data or {}).get("final_spec", {}) if spec and spec.json_data else {}
        if isinstance(final_spec, dict):
            for key in ("required_skills", "focus_areas"):
                values.extend(final_spec.get(key) or [])
        seen, unique = set(), []
        for value in values:
            if isinstance(value, str) and value.strip() and value.casefold() not in seen:
                seen.add(value.casefold())
                unique.append(value.strip())
        return unique[:15]

    async def next_question(self, interview: Interview, last_question_id: int | None) -> Question:
        total = (await self.db.execute(
            select(func.count(Question.id)).where(Question.interview_id == interview.id)
        )).scalar_one()
        max_questions = int((interview.config or {}).get("max_questions", 20))
        if total >= max_questions:
            raise ConflictError("This interview reached its question limit. End the interview to see your report.",
                                code="QUESTION_LIMIT_REACHED")
        if interview.duration_minutes and interview.started_at:
            started = interview.started_at
            if started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            elapsed_minutes = (datetime.now(timezone.utc) - started).total_seconds() / 60
            if elapsed_minutes >= interview.duration_minutes:
                raise ConflictError("This interview reached its time limit. End it to see your report.",
                                    code="TIME_LIMIT_REACHED")

        if last_question_id is None:
            planned = await self._next_planned(interview.id, after_sequence=0)
            if planned is None:
                raise NotFoundError("No more questions available for this interview")
            await self._mark_asked(interview, planned)
            return planned

        last = (await self.db.execute(select(Question).where(
            Question.id == last_question_id, Question.interview_id == interview.id
        ))).scalar_one_or_none()
        if last is None:
            raise NotFoundError("Last question ID not found in this interview")

        latest_answer = (await self.db.execute(
            select(Answer).where(Answer.question_id == last.id).order_by(Answer.id.desc()).limit(1)
        )).scalar_one_or_none()
        if latest_answer is None and last.skipped_at is None:
            raise ConflictError("Answer or skip the current question first.", code="CURRENT_QUESTION_UNANSWERED")

        follow_up_count = (await self.db.execute(
            select(func.count(Question.id)).where(Question.parent_question_id == last.id)
        )).scalar_one()
        max_follow_ups = int((interview.config or {}).get("max_follow_ups", 1))
        remaining = max(1, max_questions - total)

        if latest_answer is not None and follow_up_count < max_follow_ups and remaining > 1:
            decision = await AdaptiveInterviewerAgent(self.llm).decide(
                job_context=await self._job_context(interview),
                question=last.question,
                answer=latest_answer.answer,
                competencies=await self._competencies(interview),
                remaining_budget=remaining,
                current_difficulty=interview.difficulty,
                recent_scores=await self._recent_scores(interview.id),
            )
            if decision.ask_follow_up and decision.question:
                max_sequence = (await self.db.execute(
                    select(func.max(Question.sequence)).where(Question.interview_id == interview.id)
                )).scalar_one() or 0
                follow_up = Question(
                    user_id=interview.user_id,
                    interview_id=interview.id,
                    question=decision.question.strip(),
                    question_type="follow_up",
                    difficulty=decision.difficulty or last.difficulty,
                    sequence=max_sequence + 1,
                    competency=decision.competency or last.competency,
                    rationale=decision.rationale,
                    is_follow_up=True,
                    parent_question_id=last.id,
                    follow_up_type=decision.follow_up_type,
                )
                self.db.add(follow_up)
                if decision.difficulty and decision.difficulty != last.difficulty:
                    config = dict(interview.config or {})
                    changes = list(config.get("difficulty_changes") or [])
                    changes.append({
                        "question_id": last.id,
                        "from": last.difficulty,
                        "to": decision.difficulty,
                        "reason": decision.rationale or "Adaptive difficulty adjustment",
                        "at": datetime.now(timezone.utc).isoformat(),
                    })
                    config["difficulty_changes"] = changes[-20:]
                    interview.config = config
                await self._mark_asked(interview, follow_up, commit=False)
                await self.db.commit()
                await self.db.refresh(follow_up)
                return follow_up

        planned = await self._next_planned(interview.id, after_sequence=last.sequence)
        if planned is None:
            raise NotFoundError("No more questions available for this interview")
        await self._mark_asked(interview, planned)
        return planned

    async def _next_planned(self, interview_id: int, *, after_sequence: int) -> Question | None:
        return (await self.db.execute(
            select(Question)
            .where(
                Question.interview_id == interview_id,
                Question.sequence > after_sequence,
                Question.skipped_at.is_(None),
                ~Question.answers.any(),
            )
            .order_by(Question.sequence).limit(1)
        )).scalar_one_or_none()

    async def _mark_asked(self, interview: Interview, question: Question, *, commit: bool = True) -> None:
        question.asked_at = datetime.now(timezone.utc)
        if interview.status == InterviewStatus.PREPARING.value:
            interview.status = InterviewStatus.IN_PROGRESS.value
            interview.started_at = interview.started_at or datetime.now(timezone.utc)
        if commit:
            await self.db.commit()

    async def _recent_scores(self, interview_id: int) -> list[int]:
        rows = (await self.db.execute(
            select(Evaluation.technical_score)
            .join(Answer, Answer.id == Evaluation.answer_id)
            .join(Question, Question.id == Answer.question_id)
            .where(Question.interview_id == interview_id)
            .order_by(Evaluation.id.desc()).limit(3)
        )).scalars().all()
        return [int(score) for score in rows]

    async def coverage(self, interview_id: int) -> dict:
        questions = (await self.db.execute(
            select(Question).where(Question.interview_id == interview_id).order_by(Question.sequence)
        )).scalars().all()
        answers = (await self.db.execute(
            select(Answer.question_id, func.max(Answer.id))
            .join(Question, Question.id == Answer.question_id)
            .where(Question.interview_id == interview_id)
            .group_by(Answer.question_id)
        )).all()
        answered_ids = {question_id for question_id, _ in answers}

        assessments = (await self.db.execute(
            select(CompetencyEvaluation).where(CompetencyEvaluation.interview_id == interview_id)
            .order_by(CompetencyEvaluation.id)
        )).scalars().all()
        by_competency: dict[str, dict] = {}
        for item in assessments:
            entry = by_competency.setdefault(item.competency, {
                "competency": item.competency,
                "scores": [],
                "confidence": [],
                "evidence": [],
                "missing_evidence": [],
            })
            entry["scores"].append(item.score)
            entry["confidence"].append(item.confidence)
            entry["evidence"].extend(item.evidence or [])
            entry["missing_evidence"].extend(item.missing_evidence or [])

        assessed = []
        for name, entry in by_competency.items():
            assessed.append({
                "competency": name,
                "average_score": round(sum(entry["scores"]) / len(entry["scores"]), 2),
                "confidence": round(sum(entry["confidence"]) / len(entry["confidence"]), 2),
                "evidence": entry["evidence"][:10],
                "missing_evidence": entry["missing_evidence"][:10],
            })

        covered_names = {q.competency for q in questions if q.competency}
        interview = await self.db.get(Interview, interview_id)
        targets = await self._competencies(interview) if interview else []
        uncovered = [target for target in targets if target.casefold() not in {c.casefold() for c in covered_names}]
        return {
            "interview_id": interview_id,
            "assessed": assessed,
            "uncovered": uncovered,
            "total_questions": len(questions),
            "answered_questions": len(answered_ids),
        }