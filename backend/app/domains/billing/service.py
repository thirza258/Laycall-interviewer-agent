"""Configurable plans, entitlements and quota enforcement.

No payment provider is wired in. Subscriptions are created from the default
plan, changed by an administrator, or updated by a future verified billing
webhook. Entitlement checks never trust a client-side redirect.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError, ValidationAppError
from app.db.models.billing import Subscription, SubscriptionPlan, UsageEvent
from app.db.models.interview import Interview

logger = logging.getLogger(__name__)

DEFAULT_PLANS = [
    {
        "slug": "free", "name": "Free", "price_monthly": 0, "sort_order": 0,
        "description": "Limited practice for individual job seekers.",
        "features": {
            "interviews": True, "coaching": False, "coding": False,
            "system_design": False, "voice": False, "assessments": True,
            "roadmaps": False, "organization": False,
        },
        "quotas": {
            "interviews_per_month": 3, "voice_minutes_per_month": 0,
            "coding_executions_per_month": 0, "coaching_plans_per_month": 0,
            "assessments_per_month": 2, "storage_mb": 20, "seats": 1,
        },
    },
    {
        "slug": "pro", "name": "Pro", "price_monthly": 0, "sort_order": 1,
        "description": "Advanced interviews, coaching and analytics for serious candidates.",
        "features": {
            "interviews": True, "coaching": True, "coding": True,
            "system_design": True, "voice": True, "assessments": True,
            "roadmaps": True, "organization": False,
        },
        "quotas": {
            "interviews_per_month": 100, "voice_minutes_per_month": 300,
            "coding_executions_per_month": 100, "coaching_plans_per_month": 20,
            "assessments_per_month": 50, "storage_mb": 1024, "seats": 1,
        },
    },
    {
        "slug": "team", "name": "Team", "price_monthly": 0, "sort_order": 2,
        "description": "Shared HR workspace for small organizations.",
        "features": {
            "interviews": True, "coaching": True, "coding": True,
            "system_design": True, "voice": True, "assessments": True,
            "roadmaps": True, "organization": True,
        },
        "quotas": {
            "interviews_per_month": 500, "voice_minutes_per_month": 1200,
            "coding_executions_per_month": 300, "coaching_plans_per_month": 100,
            "assessments_per_month": 200, "storage_mb": 10240, "seats": 10,
        },
    },
    {
        "slug": "business", "name": "Business", "price_monthly": 0, "sort_order": 3,
        "description": "Advanced administration and analytics for larger organizations.",
        "features": {
            "interviews": True, "coaching": True, "coding": True,
            "system_design": True, "voice": True, "assessments": True,
            "roadmaps": True, "organization": True,
        },
        "quotas": {
            "interviews_per_month": 5000, "voice_minutes_per_month": 12000,
            "coding_executions_per_month": 5000, "coaching_plans_per_month": 1000,
            "assessments_per_month": 5000, "storage_mb": 102400, "seats": 100,
        },
    },
]

USAGE_KIND_TO_QUOTA = {
    "coding_execution": "coding_executions_per_month",
    "voice_minutes": "voice_minutes_per_month",
    "coaching_plan": "coaching_plans_per_month",
    "assessment": "assessments_per_month",
}


class SubscriptionService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def ensure_plans(self) -> None:
        existing = set((await self.db.execute(select(SubscriptionPlan.slug))).scalars().all())
        for plan in DEFAULT_PLANS:
            if plan["slug"] in existing:
                continue
            self.db.add(SubscriptionPlan(**plan))
        await self.db.commit()

    async def get_plan(self, slug: str) -> SubscriptionPlan:
        await self.ensure_plans()
        plan = (await self.db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.slug == slug)
        )).scalar_one_or_none()
        if plan is None:
            raise NotFoundError("Subscription plan not found")
        return plan

    async def list_plans(self) -> list[SubscriptionPlan]:
        await self.ensure_plans()
        return list((await self.db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.is_active.is_(True))
            .order_by(SubscriptionPlan.sort_order)
        )).scalars().all())

    async def get_user_plan(self, user_id: str) -> tuple[SubscriptionPlan, Subscription]:
        await self.ensure_plans()
        subscription = (await self.db.execute(
            select(Subscription).where(
                Subscription.user_id == user_id, Subscription.status == "active"
            ).order_by(Subscription.created_at.desc()).limit(1)
        )).scalar_one_or_none()
        if subscription is None:
            plan = await self.get_plan(get_settings().DEFAULT_PLAN_SLUG)
            subscription = Subscription(
                id=str(uuid.uuid4()), user_id=user_id, plan_id=plan.id, status="active",
            )
            self.db.add(subscription)
            await self.db.commit()
            await self.db.refresh(subscription)
        plan = await self.db.get(SubscriptionPlan, subscription.plan_id)
        return plan, subscription

    async def assign_plan(self, user_id: str, plan_slug: str) -> Subscription:
        plan = await self.get_plan(plan_slug)
        current = (await self.db.execute(
            select(Subscription).where(
                Subscription.user_id == user_id, Subscription.status == "active"
            )
        )).scalars().all()
        for row in current:
            row.status = "cancelled"
        subscription = Subscription(
            id=str(uuid.uuid4()), user_id=user_id, plan_id=plan.id, status="active",
        )
        self.db.add(subscription)
        await self.db.commit()
        await self.db.refresh(subscription)
        return subscription

    async def usage(self, user_id: str) -> dict:
        plan, subscription = await self.get_user_plan(user_id)
        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        interviews = (await self.db.execute(
            select(func.count(Interview.id)).where(
                Interview.user_id == user_id, Interview.created_at >= month_start
            )
        )).scalar_one()
        events = (await self.db.execute(
            select(UsageEvent.kind, func.sum(UsageEvent.quantity), func.sum(UsageEvent.cost_usd))
            .where(UsageEvent.user_id == user_id, UsageEvent.occurred_at >= month_start)
            .group_by(UsageEvent.kind)
        )).all()
        event_usage = {kind: {"quantity": round(float(quantity or 0), 2), "cost_usd": round(float(cost or 0), 6)}
                       for kind, quantity, cost in events}
        quotas = dict(plan.quotas or {})
        used = {
            "interviews": interviews,
            "voice_minutes": event_usage.get("voice_minutes", {}).get("quantity", 0),
            "coding_executions": event_usage.get("coding_execution", {}).get("quantity", 0),
        }
        return {
            "plan": {"slug": plan.slug, "name": plan.name, "features": plan.features, "quotas": quotas},
            "period_start": month_start.isoformat(),
            "subscription_status": subscription.status,
            "used": used,
            "events": event_usage,
            "remaining": {
                "interviews": max(0, int(quotas.get("interviews_per_month", 0)) - interviews),
                "voice_minutes": max(0, float(quotas.get("voice_minutes_per_month", 0)) - used["voice_minutes"]),
                "coding_executions": max(0, int(quotas.get("coding_executions_per_month", 0)) - used["coding_executions"]),
            },
        }

    async def check_feature(self, user_id: str, feature: str) -> SubscriptionPlan:
        plan, _ = await self.get_user_plan(user_id)
        if not get_settings().SUBSCRIPTIONS_ENFORCED or get_settings().IS_TESTING:
            return plan
        if not (plan.features or {}).get(feature):
            raise AppError(
                403, "PLAN_FEATURE_UNAVAILABLE",
                f"Your {plan.name} plan does not include {feature.replace('_', ' ')}. "
                "Choose an available plan to continue.",
            )
        return plan

    async def check_quota(self, user_id: str, quota: str) -> SubscriptionPlan:
        plan, _ = await self.get_user_plan(user_id)
        if not get_settings().SUBSCRIPTIONS_ENFORCED or get_settings().IS_TESTING:
            return plan
        limit = plan.quotas.get(quota)
        if limit is None or limit <= 0:
            raise AppError(
                429, "QUOTA_EXHAUSTED",
                f"Your {plan.name} plan has no remaining {quota.replace('_', ' ')}. "
                "Review your plan and usage to continue.",
            )
        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if quota == "interviews_per_month":
            used = (await self.db.execute(
                select(func.count(Interview.id)).where(
                    Interview.user_id == user_id, Interview.created_at >= month_start
                )
            )).scalar_one()
        else:
            kind = next((key for key, value in USAGE_KIND_TO_QUOTA.items() if value == quota), None)
            used = 0
            if kind:
                used = (await self.db.execute(
                    select(func.coalesce(func.sum(UsageEvent.quantity), 0)).where(
                        UsageEvent.user_id == user_id,
                        UsageEvent.kind == kind,
                        UsageEvent.occurred_at >= month_start,
                    )
                )).scalar_one()
        if float(used) >= float(limit):
            raise AppError(
                429, "QUOTA_EXHAUSTED",
                f"You have reached the {plan.name} plan limit for {quota.replace('_', ' ')} this month. "
                "Quotas reset at the start of next month.",
            )
        return plan

    async def check_storage(self, user_id: str, additional_bytes: int) -> SubscriptionPlan:
        plan, _ = await self.get_user_plan(user_id)
        if not get_settings().SUBSCRIPTIONS_ENFORCED or get_settings().IS_TESTING:
            return plan
        from app.db.models.resume import Resume

        used = (await self.db.execute(
            select(func.coalesce(func.sum(Resume.size_bytes), 0)).where(Resume.user_id == user_id)
        )).scalar_one()
        limit_mb = float(plan.quotas.get("storage_mb", 0))
        if limit_mb <= 0 or (float(used) + additional_bytes) > limit_mb * 1024 * 1024:
            raise AppError(
                413, "STORAGE_QUOTA_EXHAUSTED",
                f"Storing this file would exceed your {plan.name} plan storage limit. "
                "Delete an old resume or choose a larger plan.",
            )
        return plan