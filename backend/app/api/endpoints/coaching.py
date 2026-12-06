"""Career coaching API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security.audit import record_audit
from app.core.security.deps import require_verified_user
from app.core.security.permissions import get_interview_for_user
from app.db.models.identity import User
from app.db.session import get_db
from app.domains.billing.service import SubscriptionService
from app.domains.coaching.service import CoachingService
from app.llm.client import OpenRouterClient, get_openrouter_client
from app.schemas.intelligence import (
    CoachingItemResponse,
    CoachingItemUpdate,
    CoachingPlanCreate,
    CoachingPlanResponse,
    CoachingProgressCreate,
)

router = APIRouter(prefix="/api/v1/coaching", tags=["coaching"])


def _plan_response(plan, items) -> CoachingPlanResponse:
    return CoachingPlanResponse(
        id=plan.id,
        title=plan.title,
        status=plan.status,
        source_interview_id=plan.source_interview_id,
        target_role=plan.target_role,
        summary=plan.summary,
        focus_competencies=plan.focus_competencies or [],
        verified_capabilities=plan.verified_capabilities or [],
        ai_suggestions=plan.ai_suggestions or [],
        items=[
            CoachingItemResponse(
                id=item.id, sequence=item.sequence, competency=item.competency,
                objective=item.objective, current_level=item.current_level,
                target_level=item.target_level, activities=item.activities or [],
                exercises=item.exercises or [], estimated_effort=item.estimated_effort,
                completion_criteria=item.completion_criteria, status=item.status,
                completed_at=item.completed_at,
            )
            for item in items
        ],
        created_at=plan.created_at,
    )


@router.post("/plans", response_model=CoachingPlanResponse, status_code=201)
async def create_plan(payload: CoachingPlanCreate, request: Request,
                      db: AsyncSession = Depends(get_db),
                      user: User = Depends(require_verified_user),
                      llm: OpenRouterClient = Depends(get_openrouter_client)):
    if payload.interview_id is not None:
        await get_interview_for_user(db, payload.interview_id, user, request=request)
    subscriptions = SubscriptionService(db)
    await subscriptions.check_feature(user.id, "coaching")
    await subscriptions.check_quota(user.id, "coaching_plans_per_month")
    service = CoachingService(db, llm)
    plan = await service.generate_plan(
        user_id=user.id,
        interview_id=payload.interview_id,
        target_role=payload.target_role,
        goals=payload.goals,
    )
    items = await service.items(plan.id)
    from app.services.metering import record_usage
    await record_usage(db, user_id=user.id, kind="coaching_plan")
    await record_audit(db, action="coaching.plan.created", user_id=user.id,
                       resource_type="coaching_plan", resource_id=plan.id)
    from app.services.notifications import dispatch_push, notify
    notification = await notify(
        db, user_id=user.id, type="learning_plan",
        title="Your learning plan is ready",
        body="Open Laycall to see your focus areas and practice exercises.",
        data={"plan_id": plan.id}, sensitive=False,
    )
    await db.commit()
    await dispatch_push(db, notification)
    return _plan_response(plan, items)


@router.get("/plans", response_model=list[CoachingPlanResponse])
async def list_plans(db: AsyncSession = Depends(get_db), user: User = Depends(require_verified_user)):
    service = CoachingService(db)
    plans = await service.list_plans(user.id)
    return [_plan_response(plan, await service.items(plan.id)) for plan in plans]


@router.get("/plans/{plan_id}", response_model=CoachingPlanResponse)
async def get_plan(plan_id: str, db: AsyncSession = Depends(get_db),
                   user: User = Depends(require_verified_user)):
    service = CoachingService(db)
    plan = await service.get_plan(user.id, plan_id)
    return _plan_response(plan, await service.items(plan.id))


@router.patch("/plans/{plan_id}/items/{item_id}", response_model=CoachingItemResponse)
async def update_item(plan_id: str, item_id: str, payload: CoachingItemUpdate,
                      db: AsyncSession = Depends(get_db),
                      user: User = Depends(require_verified_user)):
    item = await CoachingService(db).update_item_status(user.id, plan_id, item_id, payload.status)
    return CoachingItemResponse(
        id=item.id, sequence=item.sequence, competency=item.competency,
        objective=item.objective, current_level=item.current_level,
        target_level=item.target_level, activities=item.activities or [],
        exercises=item.exercises or [], estimated_effort=item.estimated_effort,
        completion_criteria=item.completion_criteria, status=item.status,
        completed_at=item.completed_at,
    )


@router.post("/progress", status_code=201)
async def record_progress(payload: CoachingProgressCreate, db: AsyncSession = Depends(get_db),
                          user: User = Depends(require_verified_user)):
    entry = await CoachingService(db).record_progress(
        user.id, plan_id=payload.plan_id, item_id=payload.item_id, note=payload.note,
        evidence=payload.evidence, progress_percent=payload.progress_percent,
    )
    return {
        "id": entry.id, "plan_id": entry.plan_id, "item_id": entry.item_id,
        "progress_percent": entry.progress_percent, "created_at": entry.created_at,
    }


@router.get("/progress")
async def progress(db: AsyncSession = Depends(get_db), user: User = Depends(require_verified_user)):
    return await CoachingService(db).progress_summary(user.id)