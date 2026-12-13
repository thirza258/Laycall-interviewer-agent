"""Coaching plans, action items and progress tracking."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.career_coach import CareerCoachAgent
from app.core.errors import NotFoundError
from app.db.models.coaching import CoachingPlan, CoachingPlanItem, CoachingProgress
from app.db.models.competency import CompetencyEvaluation
from app.db.models.identity import User
from app.db.models.interview import Interview
from app.db.models.interview_report import InterviewReport
from app.db.models.resume import Resume
from app.llm.client import get_openrouter_client

logger = logging.getLogger(__name__)


class CoachingService:
    def __init__(self, db: AsyncSession, llm_client=None):
        self.db = db
        self.llm = llm_client or get_openrouter_client()

    async def generate_plan(
        self,
        *,
        user_id: str,
        interview_id: int | None = None,
        target_role: str | None = None,
        goals: str | None = None,
    ) -> CoachingPlan:
        user = await self.db.get(User, user_id)
        if user is None:
            raise NotFoundError("User not found")

        profile = {
            "display_name": user.display_name,
            "target_role": (user.profile.target_role if user.profile else None),
            "current_role": (user.profile.current_role if user.profile else None),
            "seniority": (user.profile.seniority if user.profile else None),
            "skills": (user.profile.skills if user.profile else []) or [],
            "career_goals": (user.profile.career_goals if user.profile else None),
        }
        resume = (await self.db.execute(
            select(Resume).where(Resume.user_id == user_id)
            .order_by(Resume.created_at.desc()).limit(1)
        )).scalar_one_or_none()

        evaluation_stmt = (
            select(CompetencyEvaluation)
            .where(CompetencyEvaluation.user_id == user_id)
            .order_by(CompetencyEvaluation.created_at.desc()).limit(30)
        )
        if interview_id is not None:
            evaluation_stmt = evaluation_stmt.where(CompetencyEvaluation.interview_id == interview_id)
        evaluations = [
            {
                "competency": row.competency,
                "score": row.score,
                "confidence": row.confidence,
                "missing_evidence": row.missing_evidence,
                "recommendation": row.recommendation,
            }
            for row in (await self.db.execute(evaluation_stmt)).scalars().all()
        ]
        reports = (await self.db.execute(
            select(InterviewReport).where(InterviewReport.user_id == user_id)
            .order_by(InterviewReport.generated_at.desc()).limit(10)
        )).scalars().all()
        history = [
            {
                "overall_score": row.overall_score,
                "technical_score": row.technical_score,
                "communication_score": row.communication_score,
                "weaknesses": row.weaknesses,
                "generated_at": row.generated_at.isoformat() if row.generated_at else None,
            }
            for row in reports
        ]

        draft = await CareerCoachAgent(self.llm).create_plan(
            profile=profile,
            resume_text=resume.raw_text if resume else "",
            evaluations=evaluations,
            goals=goals or profile.get("career_goals"),
            history=history,
            target_role=target_role or profile.get("target_role"),
        )

        verified: list[dict] = []
        grouped: dict[str, list[CompetencyEvaluation]] = {}
        for row in (await self.db.execute(
            select(CompetencyEvaluation).where(CompetencyEvaluation.user_id == user_id)
        )).scalars().all():
            grouped.setdefault(row.competency, []).append(row)
        for competency, rows in grouped.items():
            average = sum(item.score for item in rows) / len(rows)
            confidence = sum(item.confidence for item in rows) / len(rows)
            if average >= 4 and confidence >= 0.5:
                verified.append({
                    "competency": competency,
                    "average_score": round(average, 2),
                    "confidence": round(confidence, 2),
                    "observations": len(rows),
                })

        plan = CoachingPlan(
            id=str(uuid.uuid4()),
            user_id=user_id,
            title=draft.title[:200],
            status="active",
            source_interview_id=interview_id,
            target_role=target_role or profile.get("target_role"),
            summary=draft.summary,
            focus_competencies=draft.focus_competencies,
            verified_capabilities=verified,
            ai_suggestions=[item.objective for item in draft.items][:10],
        )
        self.db.add(plan)
        for index, item in enumerate(draft.items, start=1):
            self.db.add(CoachingPlanItem(
                id=str(uuid.uuid4()),
                plan_id=plan.id,
                sequence=index,
                competency=item.competency,
                objective=item.objective,
                current_level=item.current_level,
                target_level=item.target_level,
                activities=item.activities,
                exercises=item.exercises,
                estimated_effort=item.estimated_effort,
                completion_criteria=item.completion_criteria,
            ))
        await self.db.commit()
        await self.db.refresh(plan)
        return plan

    async def list_plans(self, user_id: str) -> list[CoachingPlan]:
        return list((await self.db.execute(
            select(CoachingPlan).where(CoachingPlan.user_id == user_id)
            .order_by(CoachingPlan.created_at.desc())
        )).scalars().all())

    async def get_plan(self, user_id: str, plan_id: str) -> CoachingPlan:
        plan = (await self.db.execute(
            select(CoachingPlan).where(CoachingPlan.id == plan_id, CoachingPlan.user_id == user_id)
        )).scalar_one_or_none()
        if plan is None:
            raise NotFoundError("Coaching plan not found")
        return plan

    async def items(self, plan_id: str) -> list[CoachingPlanItem]:
        return list((await self.db.execute(
            select(CoachingPlanItem).where(CoachingPlanItem.plan_id == plan_id)
            .order_by(CoachingPlanItem.sequence)
        )).scalars().all())

    async def update_item_status(self, user_id: str, plan_id: str, item_id: str, status: str) -> CoachingPlanItem:
        plan = await self.get_plan(user_id, plan_id)
        item = (await self.db.execute(
            select(CoachingPlanItem).where(
                CoachingPlanItem.id == item_id, CoachingPlanItem.plan_id == plan.id
            )
        )).scalar_one_or_none()
        if item is None:
            raise NotFoundError("Coaching item not found")
        item.status = status
        item.completed_at = datetime.now(timezone.utc) if status == "completed" else None
        remaining = (await self.db.execute(
            select(func.count(CoachingPlanItem.id)).where(
                CoachingPlanItem.plan_id == plan.id, CoachingPlanItem.status != "completed"
            )
        )).scalar_one()
        if remaining == 0:
            plan.status = "completed"
        await self.db.commit()
        await self.db.refresh(item)
        return item

    async def record_progress(self, user_id: str, *, plan_id: str, item_id: str | None,
                              note: str | None, evidence: str | None,
                              progress_percent: int) -> CoachingProgress:
        plan = await self.get_plan(user_id, plan_id)
        if item_id:
            item = (await self.db.execute(
                select(CoachingPlanItem).where(
                    CoachingPlanItem.id == item_id, CoachingPlanItem.plan_id == plan.id
                )
            )).scalar_one_or_none()
            if item is None:
                raise NotFoundError("Coaching item not found")
        entry = CoachingProgress(
            id=str(uuid.uuid4()),
            user_id=user_id,
            plan_id=plan.id,
            item_id=item_id,
            note=note,
            evidence=evidence,
            progress_percent=progress_percent,
        )
        self.db.add(entry)
        if item_id and progress_percent >= 100:
            item = await self.db.get(CoachingPlanItem, item_id)
            if item is not None:
                item.status = "completed"
                item.completed_at = item.completed_at or datetime.now(timezone.utc)
        await self.db.commit()
        await self.db.refresh(entry)
        return entry

    async def progress_summary(self, user_id: str) -> dict:
        plans = await self.list_plans(user_id)
        result = []
        for plan in plans:
            items = await self.items(plan.id)
            completed = sum(1 for item in items if item.status == "completed")
            result.append({
                "plan_id": plan.id,
                "title": plan.title,
                "status": plan.status,
                "items_total": len(items),
                "items_completed": completed,
                "completion_percent": round(completed / len(items) * 100) if items else 0,
            })
        entries = (await self.db.execute(
            select(CoachingProgress).where(CoachingProgress.user_id == user_id)
            .order_by(CoachingProgress.created_at.desc()).limit(20)
        )).scalars().all()
        return {
            "plans": result,
            "recent_progress": [
                {
                    "plan_id": entry.plan_id,
                    "item_id": entry.item_id,
                    "progress_percent": entry.progress_percent,
                    "note": entry.note,
                    "created_at": entry.created_at,
                }
                for entry in entries
            ],
        }