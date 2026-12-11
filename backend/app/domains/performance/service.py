"""Longitudinal performance analytics and milestones."""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.coaching import CoachingPlan
from app.db.models.competency import CompetencyEvaluation
from app.db.models.interview import Interview
from app.db.models.interview_report import InterviewReport
from app.db.models.performance import PerformanceMilestone


class PerformanceService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def summary(self, user_id: str) -> dict:
        reports = (await self.db.execute(
            select(InterviewReport).where(InterviewReport.user_id == user_id)
            .order_by(InterviewReport.generated_at.asc())
        )).scalars().all()
        evaluations = (await self.db.execute(
            select(CompetencyEvaluation).where(CompetencyEvaluation.user_id == user_id)
            .order_by(CompetencyEvaluation.created_at.asc())
        )).scalars().all()

        competencies: dict[str, list[CompetencyEvaluation]] = defaultdict(list)
        for row in evaluations:
            competencies[row.competency].append(row)
        competency_summary = []
        for name, rows in competencies.items():
            scores = [row.score for row in rows]
            competency_summary.append({
                "competency": name,
                "average_score": round(sum(scores) / len(scores), 2),
                "latest_score": scores[-1],
                "first_score": scores[0],
                "confidence": round(sum(row.confidence for row in rows) / len(rows), 2),
                "observations": len(rows),
                "trend": round(scores[-1] - scores[0], 2) if len(scores) > 1 else 0,
                "missing_evidence": (rows[-1].missing_evidence or [])[:5],
            })
        competency_summary.sort(key=lambda item: item["average_score"])

        trend = [
            {
                "interview_id": report.interview_id,
                "date": report.generated_at.isoformat() if report.generated_at else None,
                "overall_score": report.overall_score,
                "technical_score": report.technical_score,
                "communication_score": report.communication_score,
            }
            for report in reports
        ]

        improvements: dict = {}
        if len(reports) >= 2:
            improvements = {
                "overall": round((reports[-1].overall_score or 0) - (reports[0].overall_score or 0), 2),
                "technical": round((reports[-1].technical_score or 0) - (reports[0].technical_score or 0), 2),
                "communication": round((reports[-1].communication_score or 0) - (reports[0].communication_score or 0), 2),
            }

        await self._refresh_milestones(user_id, reports, competency_summary)
        milestones = (await self.db.execute(
            select(PerformanceMilestone).where(PerformanceMilestone.user_id == user_id)
            .order_by(PerformanceMilestone.achieved_at.desc())
        )).scalars().all()

        return {
            "interviews_completed": len(reports),
            "average_score": round(sum(r.overall_score or 0 for r in reports) / len(reports), 1) if reports else None,
            "technical_average": round(sum(r.technical_score or 0 for r in reports) / len(reports), 1) if reports else None,
            "communication_average": round(sum(r.communication_score or 0 for r in reports) / len(reports), 1) if reports else None,
            "competencies": competency_summary,
            "trend": trend,
            "milestones": [
                {
                    "key": row.key, "title": row.title, "description": row.description,
                    "meta": row.meta, "achieved_at": row.achieved_at,
                }
                for row in milestones
            ],
            "improvements": improvements,
        }

    async def _refresh_milestones(self, user_id: str, reports: list[InterviewReport],
                                  competencies: list[dict]) -> None:
        existing = {
            row.key for row in (await self.db.execute(
                select(PerformanceMilestone).where(PerformanceMilestone.user_id == user_id)
            )).scalars().all()
        }
        candidates: list[tuple[str, str, str, dict]] = []
        interview_count = (await self.db.execute(
            select(func.count(Interview.id)).where(Interview.user_id == user_id)
        )).scalar_one()
        if interview_count:
            candidates.append(("first_interview", "First interview", "You completed your first interview session.", {}))
        if reports:
            candidates.append(("first_completed", "First report", "You finished an interview and received a report.", {}))
            if len(reports) >= 2 and (reports[-1].technical_score or 0) > (reports[0].technical_score or 0):
                candidates.append(("technical_improvement", "Technical score improved",
                                   "Your technical score improved between comparable interviews.",
                                   {"from": reports[0].technical_score, "to": reports[-1].technical_score}))
            improved = [item for item in competencies if item["trend"] >= 0.5]
            if improved:
                best = max(improved, key=lambda item: item["trend"])
                candidates.append(("competency_improvement", f"Improved {best['competency']}",
                                   f"Your {best['competency']} score improved by {best['trend']} points.",
                                   {"competency": best["competency"], "delta": best["trend"]}))
        completed_plans = (await self.db.execute(
            select(func.count(CoachingPlan.id)).where(
                CoachingPlan.user_id == user_id, CoachingPlan.status == "completed"
            )
        )).scalar_one()
        if completed_plans:
            candidates.append(("plan_completed", "Learning plan completed",
                               "You completed every item in a coaching plan.", {}))

        created = False
        for key, title, description, meta in candidates:
            if key in existing:
                continue
            self.db.add(PerformanceMilestone(
                id=str(uuid.uuid4()), user_id=user_id, key=key, title=title,
                description=description, meta=meta, achieved_at=datetime.now(timezone.utc),
            ))
            created = True
        if created:
            try:
                await self.db.commit()
            except IntegrityError:
                await self.db.rollback()