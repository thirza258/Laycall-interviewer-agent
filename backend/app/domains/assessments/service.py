"""Skill assessments assembled from a reviewed question bank."""
from __future__ import annotations

import logging
import random
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.assessment_evaluator import AssessmentEvaluationAgent
from app.core.errors import ConflictError, NotFoundError
from app.db.models.career import (
    AssessmentQuestion,
    AssessmentQuestionBank,
    AssessmentResponse,
    SkillAssessment,
)
from app.domains.assessments.bank import BANK
from app.llm.client import get_openrouter_client

logger = logging.getLogger(__name__)

SENIORITY_ALIASES = {"intern": "junior", "lead": "senior"}


class AssessmentService:
    def __init__(self, db: AsyncSession, llm_client=None):
        self.db = db
        self.llm = llm_client or get_openrouter_client()

    async def ensure_bank(self) -> int:
        count = (await self.db.execute(
            select(func.count(AssessmentQuestionBank.id))
        )).scalar_one()
        if count:
            return 0
        created = 0
        for item in BANK:
            self.db.add(AssessmentQuestionBank(
                role=item["role"], seniority=item["seniority"],
                competency=item["competency"], question_type=item["question_type"],
                question=item["question"], options=item["options"],
                correct_answer=item["correct_answer"], rubric=item["rubric"],
                version=1, reviewed=True, is_active=True,
            ))
            created += 1
        await self.db.commit()
        return created

    def _role_matches(self, bank_role: str, requested: str) -> bool:
        bank_role = bank_role.casefold()
        requested = requested.casefold()
        return bank_role == "general" or bank_role in requested or requested in bank_role

    async def create(self, *, user_id: str, role: str, seniority: str, domain: str | None,
                     assessment_type: str, question_count: int) -> SkillAssessment:
        await self.ensure_bank()
        seniority_key = SENIORITY_ALIASES.get(seniority, seniority)
        rows = (await self.db.execute(
            select(AssessmentQuestionBank).where(
                AssessmentQuestionBank.is_active.is_(True),
                AssessmentQuestionBank.reviewed.is_(True),
            )
        )).scalars().all()
        matching = [row for row in rows if self._role_matches(row.role, role) and row.seniority == seniority_key]
        if assessment_type != "mixed":
            matching = [row for row in matching if row.question_type == assessment_type]
        if len(matching) < question_count:
            general = [
                row for row in rows
                if row.role == "general" and row.seniority == seniority_key
                and row not in matching
                and (assessment_type == "mixed" or row.question_type == assessment_type)
            ]
            matching.extend(general)
        if not matching:
            raise ConflictError("No reviewed assessment questions are available for this role and level.")
        selected = random.sample(matching, k=min(question_count, len(matching)))

        assessment = SkillAssessment(
            id=str(uuid.uuid4()),
            user_id=user_id,
            role=role,
            seniority=seniority,
            domain=domain,
            assessment_type=assessment_type,
            status="in_progress",
        )
        self.db.add(assessment)
        for index, item in enumerate(selected, start=1):
            self.db.add(AssessmentQuestion(
                assessment_id=assessment.id,
                sequence=index,
                competency=item.competency,
                question=item.question,
                question_type=item.question_type,
                options=item.options,
                correct_answer=item.correct_answer,
                rubric=item.rubric,
            ))
        await self.db.commit()
        await self.db.refresh(assessment)
        return assessment

    async def get(self, user_id: str, assessment_id: str) -> SkillAssessment:
        assessment = (await self.db.execute(
            select(SkillAssessment).where(
                SkillAssessment.id == assessment_id, SkillAssessment.user_id == user_id
            )
        )).scalar_one_or_none()
        if assessment is None:
            raise NotFoundError("Assessment not found")
        return assessment

    async def questions(self, assessment_id: str) -> list[AssessmentQuestion]:
        return list((await self.db.execute(
            select(AssessmentQuestion).where(AssessmentQuestion.assessment_id == assessment_id)
            .order_by(AssessmentQuestion.sequence)
        )).scalars().all())

    async def submit(self, user_id: str, assessment_id: str, answers: list[dict]) -> SkillAssessment:
        assessment = await self.get(user_id, assessment_id)
        if assessment.status == "completed":
            return assessment
        questions = await self.questions(assessment.id)
        by_id = {question.id: question for question in questions}
        answer_map = {}
        for answer in answers:
            question_id = int(answer["question_id"])
            if question_id not in by_id:
                raise NotFoundError("A submitted question does not belong to this assessment")
            answer_map[question_id] = answer["response"]

        free_text: list[dict] = []
        scores_by_question: dict[int, float] = {}
        for question in questions:
            response = answer_map.get(question.id, "")
            if question.question_type == "multiple_choice":
                correct = (question.correct_answer or "").strip().casefold()
                scores_by_question[question.id] = 10.0 if response.strip().casefold() == correct else 0.0
            else:
                free_text.append({
                    "question_id": question.id,
                    "question": question.question,
                    "rubric": question.rubric,
                    "response": response,
                })

        weak_areas: list[str] = []
        next_steps: list[str] = []
        confidence = 0.75
        if free_text:
            draft = await AssessmentEvaluationAgent(self.llm).evaluate(
                role=assessment.role, seniority=assessment.seniority, items=free_text
            )
            for item in draft.question_scores:
                scores_by_question[item.question_id] = float(item.score)
                response_row = AssessmentResponse(
                    assessment_id=assessment.id,
                    question_id=item.question_id,
                    response=answer_map.get(item.question_id, ""),
                    score=item.score,
                    feedback=item.feedback,
                    evidence=item.evidence,
                )
                self.db.add(response_row)
            weak_areas = draft.weak_areas
            next_steps = draft.next_steps
            confidence = draft.confidence
        for question in questions:
            if question.question_type == "multiple_choice":
                self.db.add(AssessmentResponse(
                    assessment_id=assessment.id,
                    question_id=question.id,
                    response=answer_map.get(question.id, ""),
                    score=scores_by_question.get(question.id, 0.0),
                    feedback="Correct." if scores_by_question.get(question.id, 0) >= 10 else "Incorrect.",
                    evidence=[],
                ))

        competency_scores: dict[str, list[float]] = {}
        for question in questions:
            score = scores_by_question.get(question.id, 0.0)
            competency_scores.setdefault(question.competency, []).append(score * 10)
        competency_results = [
            {
                "competency": competency,
                "score": round(sum(values) / len(values), 1),
                "questions": len(values),
            }
            for competency, values in competency_scores.items()
        ]
        overall = round(sum(scores_by_question.get(q.id, 0) for q in questions) / max(len(questions), 1) * 10, 1)
        if not weak_areas:
            weak_areas = [item["competency"] for item in competency_results if item["score"] < 60]
        if not next_steps:
            next_steps = [
                f"Review {item['competency']} fundamentals before your next interview."
                for item in competency_results if item["score"] < 60
            ] or ["Keep practising with timed interviews and review the evidence in each answer."]

        assessment.status = "completed"
        assessment.score = overall
        assessment.confidence = confidence
        assessment.completed_at = datetime.now(timezone.utc)
        assessment.results = {
            "competency_scores": competency_results,
            "weak_areas": weak_areas[:8],
            "next_steps": next_steps[:8],
        }
        await self.db.commit()
        await self.db.refresh(assessment)
        from app.services.notifications import dispatch_push, notify

        notification = await notify(
            self.db, user_id=user_id, type="assessment_complete",
            title="Your skill assessment is ready",
            body=f"Your {assessment.role} assessment scored {overall}/100.",
            data={"assessment_id": assessment.id}, sensitive=True,
        )
        await self.db.commit()
        await dispatch_push(self.db, notification)
        return assessment

    async def list_assessments(self, user_id: str) -> list[SkillAssessment]:
        return list((await self.db.execute(
            select(SkillAssessment).where(SkillAssessment.user_id == user_id)
            .order_by(SkillAssessment.created_at.desc())
        )).scalars().all())