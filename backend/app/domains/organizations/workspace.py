"""Organization-scoped HR workspace resources and privacy-aware analytics."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.db.models.hr_interview import HrInterview
from app.db.models.organization import (
    CompetencyFramework,
    InterviewTemplate,
    Organization,
    OrganizationMember,
    QuestionLibraryItem,
)
from app.db.models.performance import InterviewerEvaluation

logger = logging.getLogger(__name__)


class WorkspaceService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # Templates
    async def list_templates(self, organization_id: str) -> list[InterviewTemplate]:
        return list((await self.db.execute(
            select(InterviewTemplate).where(InterviewTemplate.organization_id == organization_id)
            .order_by(InterviewTemplate.created_at.desc())
        )).scalars().all())

    async def create_template(self, organization_id: str, created_by: str, data: dict) -> InterviewTemplate:
        row = InterviewTemplate(id=str(uuid.uuid4()), organization_id=organization_id,
                                created_by=created_by, **data)
        self.db.add(row)
        await self.db.commit()
        await self.db.refresh(row)
        return row

    async def get_template(self, organization_id: str, template_id: str) -> InterviewTemplate:
        row = (await self.db.execute(
            select(InterviewTemplate).where(
                InterviewTemplate.id == template_id,
                InterviewTemplate.organization_id == organization_id,
            )
        )).scalar_one_or_none()
        if row is None:
            raise NotFoundError("Interview template not found")
        return row

    async def update_template(self, organization_id: str, template_id: str, data: dict) -> InterviewTemplate:
        row = await self.get_template(organization_id, template_id)
        for key, value in data.items():
            if value is not None:
                setattr(row, key, value)
        await self.db.commit()
        await self.db.refresh(row)
        return row

    async def delete_template(self, organization_id: str, template_id: str) -> None:
        row = await self.get_template(organization_id, template_id)
        await self.db.delete(row)
        await self.db.commit()

    # Question library
    async def list_questions(self, organization_id: str, *, role: str | None,
                             competency: str | None) -> list[QuestionLibraryItem]:
        stmt = select(QuestionLibraryItem).where(
            QuestionLibraryItem.organization_id == organization_id,
            QuestionLibraryItem.is_active.is_(True),
        )
        if role:
            stmt = stmt.where(QuestionLibraryItem.role.ilike(f"%{role}%"))
        if competency:
            stmt = stmt.where(QuestionLibraryItem.competency.ilike(f"%{competency}%"))
        return list((await self.db.execute(stmt.order_by(QuestionLibraryItem.created_at.desc()))).scalars().all())

    async def create_question(self, organization_id: str, created_by: str, data: dict) -> QuestionLibraryItem:
        row = QuestionLibraryItem(id=str(uuid.uuid4()), organization_id=organization_id,
                                  created_by=created_by, **data)
        self.db.add(row)
        await self.db.commit()
        await self.db.refresh(row)
        return row

    async def get_question(self, organization_id: str, question_id: str) -> QuestionLibraryItem:
        row = (await self.db.execute(
            select(QuestionLibraryItem).where(
                QuestionLibraryItem.id == question_id,
                QuestionLibraryItem.organization_id == organization_id,
            )
        )).scalar_one_or_none()
        if row is None:
            raise NotFoundError("Question not found")
        return row

    async def update_question(self, organization_id: str, question_id: str, data: dict) -> QuestionLibraryItem:
        row = await self.get_question(organization_id, question_id)
        for key, value in data.items():
            if value is not None:
                setattr(row, key, value)
        await self.db.commit()
        await self.db.refresh(row)
        return row

    async def delete_question(self, organization_id: str, question_id: str) -> None:
        row = await self.get_question(organization_id, question_id)
        row.is_active = False
        await self.db.commit()

    # Competency frameworks
    async def list_frameworks(self, organization_id: str) -> list[CompetencyFramework]:
        return list((await self.db.execute(
            select(CompetencyFramework).where(
                CompetencyFramework.organization_id == organization_id,
                CompetencyFramework.is_active.is_(True),
            ).order_by(CompetencyFramework.created_at.desc())
        )).scalars().all())

    async def create_framework(self, organization_id: str, created_by: str, data: dict) -> CompetencyFramework:
        row = CompetencyFramework(id=str(uuid.uuid4()), organization_id=organization_id,
                                  created_by=created_by, **data)
        self.db.add(row)
        await self.db.commit()
        await self.db.refresh(row)
        return row

    async def get_framework(self, organization_id: str, framework_id: str) -> CompetencyFramework:
        row = (await self.db.execute(
            select(CompetencyFramework).where(
                CompetencyFramework.id == framework_id,
                CompetencyFramework.organization_id == organization_id,
            )
        )).scalar_one_or_none()
        if row is None:
            raise NotFoundError("Competency framework not found")
        return row

    async def delete_framework(self, organization_id: str, framework_id: str) -> None:
        row = await self.get_framework(organization_id, framework_id)
        row.is_active = False
        await self.db.commit()

    # Interviewer development
    async def interviewer_metrics(self, organization_id: str) -> list[dict]:
        rows = (await self.db.execute(
            select(InterviewerEvaluation).where(InterviewerEvaluation.organization_id == organization_id)
        )).scalars().all()
        grouped: dict[str, list[InterviewerEvaluation]] = {}
        for row in rows:
            grouped.setdefault(row.user_id, []).append(row)
        result = []
        for user_id, items in grouped.items():
            def average(attribute: str) -> float | None:
                values = [getattr(item, attribute) for item in items if getattr(item, attribute) is not None]
                return round(sum(values) / len(values), 2) if values else None
            result.append({
                "user_id": user_id,
                "sessions": len(items),
                "question_quality": average("question_quality"),
                "follow_up_quality": average("follow_up_score"),
                "competency_coverage": average("competency_coverage"),
                "fairness": average("fairness_score"),
            })
        return result

    async def analytics(self, organization_id: str) -> dict:
        members = (await self.db.execute(
            select(func.count(OrganizationMember.id)).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.status == "active",
            )
        )).scalar_one()
        hr_sessions = (await self.db.execute(
            select(func.count(HrInterview.id)).where(HrInterview.organization_id == organization_id)
        )).scalar_one()
        completed_sessions = (await self.db.execute(
            select(func.count(HrInterview.id)).where(
                HrInterview.organization_id == organization_id,
                HrInterview.status == "completed",
            )
        )).scalar_one()
        evaluations = (await self.db.execute(
            select(func.count(InterviewerEvaluation.id)).where(
                InterviewerEvaluation.organization_id == organization_id
            )
        )).scalar_one()
        training_participants = (await self.db.execute(
            select(func.count(func.distinct(InterviewerEvaluation.user_id))).where(
                InterviewerEvaluation.organization_id == organization_id
            )
        )).scalar_one()
        return {
            "members": members,
            "hr_practice_sessions": hr_sessions,
            "completed_practice_sessions": completed_sessions,
            "interviewer_evaluations": evaluations,
            "training_participants": training_participants,
            "privacy_note": (
                "Organization analytics are aggregated. Resumes, transcripts and individual "
                "interview answers are never included."
            ),
        }