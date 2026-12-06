"""Plans, subscription status and usage metering API (no payment provider)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security.audit import record_audit
from app.core.security.deps import get_current_user, require_admin, require_verified_user
from app.db.models.identity import User
from app.db.session import get_db
from app.domains.billing.service import SubscriptionService

router = APIRouter(prefix="/api/v1", tags=["subscriptions"])
admin_router = APIRouter(prefix="/api/v1/admin", tags=["Administration"])


class PlanResponse(BaseModel):
    slug: str
    name: str
    description: str | None = None
    features: dict
    quotas: dict
    price_monthly: float
    currency: str


class AssignPlanRequest(BaseModel):
    plan_slug: str = Field(min_length=1, max_length=40)


class PlanUpdateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    features: dict | None = None
    quotas: dict | None = None
    price_monthly: float | None = Field(default=None, ge=0)
    is_active: bool | None = None


@router.get("/plans", response_model=list[PlanResponse])
async def plans(db: AsyncSession = Depends(get_db)):
    return [
        PlanResponse(
            slug=plan.slug, name=plan.name, description=plan.description,
            features=plan.features or {}, quotas=plan.quotas or {},
            price_monthly=plan.price_monthly, currency=plan.currency,
        )
        for plan in await SubscriptionService(db).list_plans()
    ]


@router.get("/subscriptions/me")
async def my_subscription(db: AsyncSession = Depends(get_db),
                          user: User = Depends(get_current_user)):
    plan, subscription = await SubscriptionService(db).get_user_plan(user.id)
    return {
        "plan": {"slug": plan.slug, "name": plan.name, "features": plan.features, "quotas": plan.quotas},
        "status": subscription.status,
        "current_period_start": subscription.current_period_start,
        "current_period_end": subscription.current_period_end,
        "payment_integration": "not_configured",
        "note": "Plan changes are currently performed by an administrator.",
    }


@router.get("/usage")
async def usage(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    return await SubscriptionService(db).usage(user.id)


@admin_router.patch("/plans/{plan_slug}")
async def admin_update_plan(plan_slug: str, payload: PlanUpdateRequest,
                            db: AsyncSession = Depends(get_db),
                            user: User = Depends(require_admin)):
    from sqlalchemy import select
    from app.db.models.billing import SubscriptionPlan

    plan = (await db.execute(
        select(SubscriptionPlan).where(SubscriptionPlan.slug == plan_slug)
    )).scalar_one_or_none()
    if plan is None:
        raise AppError(404, "NOT_FOUND", "Subscription plan not found.")
    for field, value in payload.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(plan, field, value)
    await record_audit(db, action="subscription.plan.updated", user_id=user.id,
                       resource_type="subscription_plan", resource_id=plan.slug,
                       meta={"fields": sorted(payload.model_dump(exclude_unset=True))})
    await db.commit()
    return {
        "slug": plan.slug, "name": plan.name, "features": plan.features,
        "quotas": plan.quotas, "price_monthly": plan.price_monthly,
        "is_active": plan.is_active,
    }


@admin_router.post("/subscriptions/{user_id}/assign")
async def admin_assign_plan(user_id: str, payload: AssignPlanRequest,
                            db: AsyncSession = Depends(get_db),
                            user: User = Depends(require_admin)):
    subscription = await SubscriptionService(db).assign_plan(user_id, payload.plan_slug)
    await record_audit(db, action="subscription.assigned", user_id=user.id,
                       resource_type="subscription", resource_id=subscription.id,
                       meta={"target_user_id": user_id, "plan": payload.plan_slug})
    await db.commit()
    return {"user_id": user_id, "plan": payload.plan_slug, "status": subscription.status}