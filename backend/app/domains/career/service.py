"""Career roadmap service."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.roadmap import RoadmapAgent
from app.core.errors import NotFoundError
from app.db.models.career import CareerRoadmap, RoadmapMilestone
from app.db.models.competency import CompetencyEvaluation
from app.db.models.identity import User
from app.db.models.interview_report import InterviewReport
from app.llm.client import get_openrouter_client

logger = logging.getLogger(__name__)


class CareerService:
    def __init__(self, db: AsyncSession, llm_client=None):
        self.db = db
        self.llm = llm_client or get_openrouter_client()

    async def _evidence(self, user: User) -> dict:
        reports = (await self.db.execute(
            select(InterviewReport).where(InterviewReport.user_id == user.id)
            .order_by(InterviewReport.generated_at.desc()).limit(10)
        )).scalars().all()
        evaluations = (await self.db.execute(
            select(CompetencyEvaluation).where(CompetencyEvaluation.user_id == user.id)
            .order_by(CompetencyEvaluation.created_at.desc()).limit(50)
        )).scalars().all()
        return {
            "profile": {
                "current_role": user.profile.current_role if user.profile else None,
                "target_role": user.profile.target_role if user.profile else None,
                "seniority": user.profile.seniority if user.profile else None,
                "skills": (user.profile.skills if user.profile else []) or [],
                "career_goals": user.profile.career_goals if user.profile else None,
            },
            "reports": [
                {
                    "overall_score": row.overall_score,
                    "technical_score": row.technical_score,
                    "communication_score": row.communication_score,
                    "weaknesses": row.weaknesses,
                }
                for row in reports
            ],
            "competency_evaluations": [
                {
                    "competency": row.competency,
                    "score": row.score,
                    "confidence": row.confidence,
                    "missing_evidence": row.missing_evidence,
                }
                for row in evaluations
            ],
        }

    async def generate_roadmap(self, *, user_id: str, payload: dict) -> CareerRoadmap:
        user = await self.db.get(User, user_id)
        if user is None:
            raise NotFoundError("User not found")
        evidence = await self._evidence(user)
        draft = await RoadmapAgent(self.llm).generate(
            current_role=payload.get("current_role") or (user.profile.current_role if user.profile else None) or "Current role",
            target_role=payload.get("target_role") or (user.profile.target_role if user.profile else None) or "Target role",
            seniority=payload.get("target_seniority") or (user.profile.seniority if user.profile else None),
            industry=payload.get("target_industry") or (user.profile.target_industry if user.profile else None),
            timeline_months=payload.get("timeline_months"),
            evidence=evidence,
        )
        roadmap = CareerRoadmap(
            id=str(uuid.uuid4()),
            user_id=user_id,
            current_role=payload.get("current_role") or "Current role",
            target_role=payload.get("target_role") or "Target role",
            target_seniority=payload.get("target_seniority"),
            target_industry=payload.get("target_industry"),
            timeline_months=payload.get("timeline_months"),
            status="active",
            summary=draft.summary,
            skill_profile=draft.skill_profile,
            gaps=draft.gaps,
        )
        self.db.add(roadmap)
        for index, milestone in enumerate(draft.milestones, start=1):
            self.db.add(RoadmapMilestone(
                id=str(uuid.uuid4()),
                roadmap_id=roadmap.id,
                sequence=index,
                title=milestone.title,
                description=milestone.description,
                skills=milestone.skills,
                projects=milestone.projects,
                interview_prep=milestone.interview_prep,
                assessment_checkpoint=milestone.assessment_checkpoint,
            ))
        await self.db.commit()
        await self.db.refresh(roadmap)
        return roadmap

    async def list_roadmaps(self, user_id: str) -> list[CareerRoadmap]:
        return list((await self.db.execute(
            select(CareerRoadmap).where(CareerRoadmap.user_id == user_id)
            .order_by(CareerRoadmap.created_at.desc())
        )).scalars().all())

    async def get_roadmap(self, user_id: str, roadmap_id: str) -> CareerRoadmap:
        roadmap = (await self.db.execute(
            select(CareerRoadmap).where(
                CareerRoadmap.id == roadmap_id, CareerRoadmap.user_id == user_id
            )
        )).scalar_one_or_none()
        if roadmap is None:
            raise NotFoundError("Career roadmap not found")
        return roadmap

    async def milestones(self, roadmap_id: str) -> list[RoadmapMilestone]:
        return list((await self.db.execute(
            select(RoadmapMilestone).where(RoadmapMilestone.roadmap_id == roadmap_id)
            .order_by(RoadmapMilestone.sequence)
        )).scalars().all())

    async def update_milestone(self, user_id: str, roadmap_id: str, milestone_id: str,
                               *, status: str | None, evidence: str | None) -> RoadmapMilestone:
        roadmap = await self.get_roadmap(user_id, roadmap_id)
        milestone = (await self.db.execute(
            select(RoadmapMilestone).where(
                RoadmapMilestone.id == milestone_id,
                RoadmapMilestone.roadmap_id == roadmap.id,
            )
        )).scalar_one_or_none()
        if milestone is None:
            raise NotFoundError("Roadmap milestone not found")
        if status is not None:
            milestone.status = status
            milestone.completed_at = datetime.now(timezone.utc) if status == "completed" else None
        if evidence is not None:
            milestone.evidence = evidence
        all_milestones = await self.milestones(roadmap.id)
        if all_milestones and all(item.status == "completed" for item in all_milestones):
            roadmap.status = "completed"
        elif roadmap.status == "completed":
            roadmap.status = "active"
        await self.db.commit()
        await self.db.refresh(milestone)
        return milestone

    async def revise(self, user_id: str, roadmap_id: str, payload: dict) -> CareerRoadmap:
        previous = await self.get_roadmap(user_id, roadmap_id)
        previous.status = "superseded"
        data = {
            "current_role": previous.current_role,
            "target_role": payload.get("target_role") or previous.target_role,
            "target_seniority": payload.get("target_seniority") or previous.target_seniority,
            "target_industry": payload.get("target_industry") or previous.target_industry,
            "timeline_months": payload.get("timeline_months") or previous.timeline_months,
        }
        await self.db.commit()
        return await self.generate_roadmap(user_id=user_id, payload=data)