"""Career roadmap API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security.audit import record_audit
from app.core.security.deps import require_verified_user
from app.db.models.identity import User
from app.db.session import get_db
from app.domains.billing.service import SubscriptionService
from app.domains.career.service import CareerService
from app.llm.client import OpenRouterClient, get_openrouter_client
from app.schemas.career import (
    MilestoneResponse,
    MilestoneUpdate,
    RoadmapCreate,
    RoadmapResponse,
    RoadmapRevision,
)

router = APIRouter(prefix="/api/v1/career", tags=["career"])


def _response(roadmap, milestones) -> RoadmapResponse:
    return RoadmapResponse(
        id=roadmap.id,
        current_role=roadmap.current_role,
        target_role=roadmap.target_role,
        target_seniority=roadmap.target_seniority,
        target_industry=roadmap.target_industry,
        timeline_months=roadmap.timeline_months,
        status=roadmap.status,
        summary=roadmap.summary,
        skill_profile=roadmap.skill_profile or {},
        gaps=roadmap.gaps or [],
        milestones=[
            MilestoneResponse(
                id=item.id, sequence=item.sequence, title=item.title,
                description=item.description, skills=item.skills or [],
                projects=item.projects or [], interview_prep=item.interview_prep or [],
                assessment_checkpoint=item.assessment_checkpoint or {},
                status=item.status, evidence=item.evidence, completed_at=item.completed_at,
            )
            for item in milestones
        ],
        generated_at=roadmap.generated_at,
    )


@router.post("/roadmaps", response_model=RoadmapResponse, status_code=201)
async def create_roadmap(payload: RoadmapCreate, request: Request,
                         db: AsyncSession = Depends(get_db),
                         user: User = Depends(require_verified_user),
                         llm: OpenRouterClient = Depends(get_openrouter_client)):
    await SubscriptionService(db).check_feature(user.id, "roadmaps")
    service = CareerService(db, llm)
    roadmap = await service.generate_roadmap(user_id=user.id, payload=payload.model_dump())
    milestones = await service.milestones(roadmap.id)
    await record_audit(db, action="career.roadmap.created", user_id=user.id,
                       resource_type="career_roadmap", resource_id=roadmap.id)
    await db.commit()
    return _response(roadmap, milestones)


@router.get("/roadmaps", response_model=list[RoadmapResponse])
async def list_roadmaps(db: AsyncSession = Depends(get_db),
                        user: User = Depends(require_verified_user)):
    service = CareerService(db)
    return [_response(roadmap, await service.milestones(roadmap.id))
            for roadmap in await service.list_roadmaps(user.id)]


@router.get("/roadmaps/{roadmap_id}", response_model=RoadmapResponse)
async def get_roadmap(roadmap_id: str, db: AsyncSession = Depends(get_db),
                      user: User = Depends(require_verified_user)):
    service = CareerService(db)
    roadmap = await service.get_roadmap(user.id, roadmap_id)
    return _response(roadmap, await service.milestones(roadmap.id))


@router.patch("/roadmaps/{roadmap_id}/milestones/{milestone_id}", response_model=MilestoneResponse)
async def update_milestone(roadmap_id: str, milestone_id: str, payload: MilestoneUpdate,
                           db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_verified_user)):
    item = await CareerService(db).update_milestone(
        user.id, roadmap_id, milestone_id, status=payload.status, evidence=payload.evidence
    )
    return MilestoneResponse(
        id=item.id, sequence=item.sequence, title=item.title, description=item.description,
        skills=item.skills or [], projects=item.projects or [],
        interview_prep=item.interview_prep or [],
        assessment_checkpoint=item.assessment_checkpoint or {}, status=item.status,
        evidence=item.evidence, completed_at=item.completed_at,
    )


@router.post("/roadmaps/{roadmap_id}/revise", response_model=RoadmapResponse)
async def revise_roadmap(roadmap_id: str, payload: RoadmapRevision,
                         db: AsyncSession = Depends(get_db),
                         user: User = Depends(require_verified_user),
                         llm: OpenRouterClient = Depends(get_openrouter_client)):
    service = CareerService(db, llm)
    roadmap = await service.revise(user.id, roadmap_id, payload.model_dump(exclude_unset=True))
    return _response(roadmap, await service.milestones(roadmap.id))


@router.delete("/roadmaps/{roadmap_id}", status_code=204)
async def delete_roadmap(roadmap_id: str, db: AsyncSession = Depends(get_db),
                         user: User = Depends(require_verified_user)):
    service = CareerService(db)
    roadmap = await service.get_roadmap(user.id, roadmap_id)
    await db.delete(roadmap)
    await db.commit()