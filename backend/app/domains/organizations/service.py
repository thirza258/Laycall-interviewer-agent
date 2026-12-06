"""Organizations, invitations and tenant-scoped membership."""
from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ConflictError, NotFoundError
from app.core.security.email import EmailService
from app.core.security.tokens import hash_token, new_opaque_token
from app.db.models.identity import User
from app.db.models.organization import (
    Organization,
    OrganizationInvitation,
    OrganizationMember,
)

logger = logging.getLogger(__name__)


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")
    return slug[:100] or "organization"


class OrganizationService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, *, user: User, name: str, slug: str | None) -> Organization:
        base = slug or _slugify(name)
        candidate = base
        for _ in range(20):
            exists = (await self.db.execute(
                select(Organization.id).where(Organization.slug == candidate)
            )).scalar_one_or_none()
            if exists is None:
                break
            candidate = f"{base}-{uuid.uuid4().hex[:6]}"
        else:
            raise ConflictError("Could not allocate an organization slug.")

        organization = Organization(
            id=str(uuid.uuid4()), name=name, slug=candidate, owner_id=user.id,
            plan_slug="team",
        )
        self.db.add(organization)
        self.db.add(OrganizationMember(
            id=str(uuid.uuid4()), organization_id=organization.id, user_id=user.id,
            role="owner", status="active",
        ))
        try:
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            raise ConflictError("An organization with that slug already exists.") from exc
        await self.db.refresh(organization)
        return organization

    async def list_for_user(self, user_id: str) -> list[dict]:
        rows = (await self.db.execute(
            select(Organization, OrganizationMember)
            .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
            .where(OrganizationMember.user_id == user_id, OrganizationMember.status == "active")
            .order_by(Organization.created_at.desc())
        )).all()
        result = []
        for organization, membership in rows:
            count = (await self.db.execute(
                select(func.count(OrganizationMember.id)).where(
                    OrganizationMember.organization_id == organization.id,
                    OrganizationMember.status == "active",
                )
            )).scalar_one()
            result.append({
                "organization": organization,
                "role": membership.role,
                "member_count": count,
            })
        return result

    async def get(self, organization_id: str) -> Organization:
        organization = await self.db.get(Organization, organization_id)
        if organization is None:
            raise NotFoundError("Organization not found")
        return organization

    async def update(self, organization: Organization, *, name: str | None,
                     settings: dict | None, plan_slug: str | None) -> Organization:
        if name is not None:
            organization.name = name
        if settings is not None:
            organization.settings = {**(organization.settings or {}), **settings}
        if plan_slug is not None:
            organization.plan_slug = plan_slug
        await self.db.commit()
        await self.db.refresh(organization)
        return organization

    async def members(self, organization_id: str) -> list[dict]:
        rows = (await self.db.execute(
            select(OrganizationMember, User)
            .join(User, User.id == OrganizationMember.user_id)
            .where(OrganizationMember.organization_id == organization_id)
            .order_by(OrganizationMember.joined_at)
        )).all()
        return [
            {
                "user_id": member.user_id,
                "email": user.email,
                "display_name": user.display_name,
                "role": member.role,
                "status": member.status,
                "joined_at": member.joined_at,
            }
            for member, user in rows
        ]

    async def invite(self, *, organization: Organization, email: str, role: str,
                     invited_by: str) -> OrganizationInvitation:
        from app.db.models.billing import SubscriptionPlan

        plan = (await self.db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.slug == organization.plan_slug)
        )).scalar_one_or_none()
        if plan is not None:
            seats = int((plan.quotas or {}).get("seats", 0))
            active_members = (await self.db.execute(
                select(func.count(OrganizationMember.id)).where(
                    OrganizationMember.organization_id == organization.id,
                    OrganizationMember.status == "active",
                )
            )).scalar_one()
            pending = (await self.db.execute(
                select(func.count(OrganizationInvitation.id)).where(
                    OrganizationInvitation.organization_id == organization.id,
                    OrganizationInvitation.accepted_at.is_(None),
                )
            )).scalar_one()
            if seats <= 0 or active_members + pending >= seats:
                raise ConflictError(
                    f"This {plan.name} plan has {seats} seat(s). Remove a member or upgrade the plan."
                )
        email = email.strip().casefold()
        existing_user = (await self.db.execute(
            select(User).where(User.email == email)
        )).scalar_one_or_none()
        if existing_user is not None:
            member = (await self.db.execute(
                select(OrganizationMember).where(
                    OrganizationMember.organization_id == organization.id,
                    OrganizationMember.user_id == existing_user.id,
                )
            )).scalar_one_or_none()
            if member is not None and member.status == "active":
                raise ConflictError("This person is already a member of the organization.")

        raw = new_opaque_token()
        invitation = OrganizationInvitation(
            id=str(uuid.uuid4()),
            organization_id=organization.id,
            email=email,
            role=role,
            token_hash=hash_token(raw),
            invited_by=invited_by,
            expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        )
        self.db.add(invitation)
        await self.db.commit()
        await self.db.refresh(invitation)
        await EmailService().send(
            to=email,
            subject=f"Join {organization.name} on Laycall",
            text=(
                f"You were invited to join {organization.name} as {role}.\n\n"
                f"Accept the invitation: {EmailService().invitation_link(raw)}\n\n"
                "This link expires in 7 days."
            ),
        )
        return invitation

    async def invitations(self, organization_id: str) -> list[OrganizationInvitation]:
        return list((await self.db.execute(
            select(OrganizationInvitation)
            .where(
                OrganizationInvitation.organization_id == organization_id,
                OrganizationInvitation.accepted_at.is_(None),
            )
            .order_by(OrganizationInvitation.created_at.desc())
        )).scalars().all())

    async def cancel_invitation(self, organization_id: str, invitation_id: str) -> None:
        invitation = (await self.db.execute(
            select(OrganizationInvitation).where(
                OrganizationInvitation.id == invitation_id,
                OrganizationInvitation.organization_id == organization_id,
            )
        )).scalar_one_or_none()
        if invitation is None:
            raise NotFoundError("Invitation not found")
        await self.db.delete(invitation)
        await self.db.commit()

    async def accept_invitation(self, *, user: User, raw_token: str) -> OrganizationMember:
        invitation = (await self.db.execute(
            select(OrganizationInvitation).where(
                OrganizationInvitation.token_hash == hash_token(raw_token)
            )
        )).scalar_one_or_none()
        now = datetime.now(timezone.utc)
        if invitation is None or invitation.accepted_at is not None:
            raise NotFoundError("Invitation not found")
        expires = invitation.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires <= now:
            raise ConflictError("This invitation has expired.")
        if invitation.email != user.email.casefold():
            raise ConflictError("This invitation was sent to a different email address.")

        membership = (await self.db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == invitation.organization_id,
                OrganizationMember.user_id == user.id,
            )
        )).scalar_one_or_none()
        if membership is None:
            membership = OrganizationMember(
                id=str(uuid.uuid4()), organization_id=invitation.organization_id,
                user_id=user.id, role=invitation.role, status="active",
            )
            self.db.add(membership)
        else:
            membership.status = "active"
            membership.role = invitation.role
        invitation.accepted_at = now
        await self.db.commit()
        await self.db.refresh(membership)
        return membership

    async def change_role(self, organization: Organization, member_user_id: str, role: str) -> OrganizationMember:
        membership = (await self.db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization.id,
                OrganizationMember.user_id == member_user_id,
            )
        )).scalar_one_or_none()
        if membership is None:
            raise NotFoundError("Member not found")
        if membership.role == "owner":
            raise ConflictError("Ownership transfer is not supported through this endpoint.")
        membership.role = role
        await self.db.commit()
        await self.db.refresh(membership)
        return membership

    async def remove_member(self, organization: Organization, member_user_id: str) -> None:
        if member_user_id == organization.owner_id:
            raise ConflictError("The organization owner cannot be removed.")
        membership = (await self.db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization.id,
                OrganizationMember.user_id == member_user_id,
            )
        )).scalar_one_or_none()
        if membership is None:
            raise NotFoundError("Member not found")
        await self.db.delete(membership)
        await self.db.commit()