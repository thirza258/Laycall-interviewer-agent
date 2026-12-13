"""Organization management and tenant-scoped HR workspace API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ForbiddenError
from app.core.security.audit import record_audit
from app.core.security.deps import require_verified_user
from app.core.security.permissions import get_org_membership, require_org_role
from app.db.models.identity import User
from app.db.models.organization import Organization
from app.db.session import get_db
from app.domains.organizations.service import OrganizationService
from app.domains.organizations.workspace import WorkspaceService
from app.schemas.organizations import (
    FrameworkCreate,
    FrameworkResponse,
    InvitationCreate,
    InvitationResponse,
    JoinOrganization,
    LibraryQuestionCreate,
    LibraryQuestionResponse,
    MemberResponse,
    MemberRoleUpdate,
    OrganizationCreate,
    OrganizationResponse,
    OrganizationUpdate,
    TemplateCreate,
    TemplateResponse,
    TemplateUpdate,
)

router = APIRouter(prefix="/api/v1/organizations", tags=["organizations"])


def _org_response(organization: Organization, role: str | None, member_count: int = 0) -> OrganizationResponse:
    return OrganizationResponse(
        id=organization.id, name=organization.name, slug=organization.slug,
        owner_id=organization.owner_id, plan_slug=organization.plan_slug,
        role=role, member_count=member_count, created_at=organization.created_at,
    )


def _invitation_response(row) -> InvitationResponse:
    return InvitationResponse(
        id=row.id, email=row.email, role=row.role, expires_at=row.expires_at,
        accepted_at=row.accepted_at, created_at=row.created_at,
    )


def _template_response(row) -> TemplateResponse:
    return TemplateResponse(
        id=row.id, name=row.name, role=row.role, seniority=row.seniority,
        department=row.department, duration_minutes=row.duration_minutes,
        competencies=row.competencies or [], stages=row.stages or [],
        config=row.config or {}, created_at=row.created_at,
    )


def _question_response(row) -> LibraryQuestionResponse:
    return LibraryQuestionResponse(
        id=row.id, question=row.question, role=row.role, competency=row.competency,
        question_type=row.question_type, difficulty=row.difficulty,
        guidance=row.guidance, is_active=row.is_active, created_at=row.created_at,
    )


def _framework_response(row) -> FrameworkResponse:
    return FrameworkResponse(
        id=row.id, name=row.name, role=row.role, seniority=row.seniority,
        competencies=row.competencies or [], is_active=row.is_active,
        created_at=row.created_at,
    )


@router.post("", response_model=OrganizationResponse, status_code=201)
async def create_organization(payload: OrganizationCreate, request: Request,
                              db: AsyncSession = Depends(get_db),
                              user: User = Depends(require_verified_user)):
    organization = await OrganizationService(db).create(
        user=user, name=payload.name, slug=payload.slug
    )
    await record_audit(db, action="organization.created", user_id=user.id,
                       resource_type="organization", resource_id=organization.id)
    await db.commit()
    return _org_response(organization, "owner", 1)


@router.get("", response_model=list[OrganizationResponse])
async def list_organizations(db: AsyncSession = Depends(get_db),
                             user: User = Depends(require_verified_user)):
    return [
        _org_response(item["organization"], item["role"], item["member_count"])
        for item in await OrganizationService(db).list_for_user(user.id)
    ]


@router.get("/{organization_id}", response_model=OrganizationResponse)
async def get_organization(organization_id: str, request: Request,
                           db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    organization = await OrganizationService(db).get(organization_id)
    members = await OrganizationService(db).members(organization_id)
    return _org_response(organization, membership.role, len(members))


@router.patch("/{organization_id}", response_model=OrganizationResponse)
async def update_organization(organization_id: str, payload: OrganizationUpdate, request: Request,
                              db: AsyncSession = Depends(get_db),
                              user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "admin")
    if payload.plan_slug is not None and not user.is_admin:
        raise ForbiddenError("Only a platform administrator can change an organization plan.")
    organization = await OrganizationService(db).update(
        await OrganizationService(db).get(organization_id),
        name=payload.name, settings=payload.settings, plan_slug=payload.plan_slug,
    )
    return _org_response(organization, membership.role, len(await OrganizationService(db).members(organization_id)))


@router.get("/{organization_id}/members", response_model=list[MemberResponse])
async def list_members(organization_id: str, request: Request, db: AsyncSession = Depends(get_db),
                       user: User = Depends(require_verified_user)):
    await get_org_membership(db, organization_id, user, request=request)
    return [MemberResponse(**item) for item in await OrganizationService(db).members(organization_id)]


@router.post("/{organization_id}/invitations", response_model=InvitationResponse, status_code=201)
async def invite_member(organization_id: str, payload: InvitationCreate, request: Request,
                        db: AsyncSession = Depends(get_db),
                        user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "hr_manager")
    if payload.role == "owner":
        raise ForbiddenError("The owner role cannot be invited.")
    if payload.role == "admin" and membership.role != "owner":
        raise ForbiddenError("Only the organization owner can invite administrators.")
    organization = await OrganizationService(db).get(organization_id)
    invitation = await OrganizationService(db).invite(
        organization=organization, email=str(payload.email), role=payload.role,
        invited_by=user.id,
    )
    await record_audit(db, action="organization.invitation.created", user_id=user.id,
                       resource_type="organization", resource_id=organization_id,
                       meta={"role": payload.role})
    await db.commit()
    return _invitation_response(invitation)


@router.get("/{organization_id}/invitations", response_model=list[InvitationResponse])
async def list_invitations(organization_id: str, request: Request,
                           db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "admin")
    rows = await OrganizationService(db).invitations(organization_id)
    return [_invitation_response(row) for row in rows]


@router.delete("/{organization_id}/invitations/{invitation_id}", status_code=204)
async def cancel_invitation(organization_id: str, invitation_id: str, request: Request,
                            db: AsyncSession = Depends(get_db),
                            user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "admin")
    await OrganizationService(db).cancel_invitation(organization_id, invitation_id)


@router.post("/join", response_model=OrganizationResponse)
async def join_organization(payload: JoinOrganization, db: AsyncSession = Depends(get_db),
                            user: User = Depends(require_verified_user)):
    membership = await OrganizationService(db).accept_invitation(user=user, raw_token=payload.token)
    organization = await OrganizationService(db).get(membership.organization_id)
    await record_audit(db, action="organization.joined", user_id=user.id,
                       resource_type="organization", resource_id=organization.id)
    await db.commit()
    return _org_response(organization, membership.role)


@router.patch("/{organization_id}/members/{member_user_id}", response_model=MemberResponse)
async def change_member_role(organization_id: str, member_user_id: str, payload: MemberRoleUpdate,
                             request: Request, db: AsyncSession = Depends(get_db),
                             user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "admin")
    if payload.role == "owner":
        raise ForbiddenError("Ownership transfer is not supported through this endpoint.")
    if payload.role == "admin" and membership.role != "owner":
        raise ForbiddenError("Only the owner can grant administrator rights.")
    organization = await OrganizationService(db).get(organization_id)
    updated = await OrganizationService(db).change_role(organization, member_user_id, payload.role)
    members = await OrganizationService(db).members(organization_id)
    member = next(item for item in members if item["user_id"] == member_user_id)
    await record_audit(db, action="organization.member.role_changed", user_id=user.id,
                       resource_type="organization", resource_id=organization_id,
                       meta={"member_user_id": member_user_id, "role": payload.role})
    await db.commit()
    return MemberResponse(**member)


@router.delete("/{organization_id}/members/{member_user_id}", status_code=204)
async def remove_member(organization_id: str, member_user_id: str, request: Request,
                        db: AsyncSession = Depends(get_db),
                        user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "admin")
    organization = await OrganizationService(db).get(organization_id)
    target = next(
        (item for item in await OrganizationService(db).members(organization_id)
         if item["user_id"] == member_user_id),
        None,
    )
    if target is None:
        raise ConflictError("Member not found")
    if target["role"] == "admin" and membership.role != "owner":
        raise ForbiddenError("Only the owner can remove an administrator.")
    await OrganizationService(db).remove_member(organization, member_user_id)
    await record_audit(db, action="organization.member.removed", user_id=user.id,
                       resource_type="organization", resource_id=organization_id,
                       meta={"member_user_id": member_user_id})
    await db.commit()


# ----------------------------------------------------------------------
# HR workspace
# ----------------------------------------------------------------------
@router.get("/{organization_id}/hr/templates", response_model=list[TemplateResponse])
async def list_templates(organization_id: str, request: Request,
                         db: AsyncSession = Depends(get_db),
                         user: User = Depends(require_verified_user)):
    await get_org_membership(db, organization_id, user, request=request)
    return [_template_response(row) for row in await WorkspaceService(db).list_templates(organization_id)]


@router.post("/{organization_id}/hr/templates", response_model=TemplateResponse, status_code=201)
async def create_template(organization_id: str, payload: TemplateCreate, request: Request,
                          db: AsyncSession = Depends(get_db),
                          user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "hr_manager")
    row = await WorkspaceService(db).create_template(
        organization_id, user.id, payload.model_dump(exclude_none=True)
    )
    return _template_response(row)


@router.patch("/{organization_id}/hr/templates/{template_id}", response_model=TemplateResponse)
async def update_template(organization_id: str, template_id: str, payload: TemplateUpdate,
                          request: Request, db: AsyncSession = Depends(get_db),
                          user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "hr_manager")
    row = await WorkspaceService(db).update_template(
        organization_id, template_id, payload.model_dump(exclude_unset=True, exclude_none=True)
    )
    return _template_response(row)


@router.delete("/{organization_id}/hr/templates/{template_id}", status_code=204)
async def delete_template(organization_id: str, template_id: str, request: Request,
                          db: AsyncSession = Depends(get_db),
                          user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "hr_manager")
    await WorkspaceService(db).delete_template(organization_id, template_id)


@router.get("/{organization_id}/hr/questions", response_model=list[LibraryQuestionResponse])
async def list_library_questions(organization_id: str, request: Request,
                                 role: str | None = None, competency: str | None = None,
                                 db: AsyncSession = Depends(get_db),
                                 user: User = Depends(require_verified_user)):
    await get_org_membership(db, organization_id, user, request=request)
    rows = await WorkspaceService(db).list_questions(organization_id, role=role, competency=competency)
    return [_question_response(row) for row in rows]


@router.post("/{organization_id}/hr/questions", response_model=LibraryQuestionResponse, status_code=201)
async def create_library_question(organization_id: str, payload: LibraryQuestionCreate,
                                  request: Request, db: AsyncSession = Depends(get_db),
                                  user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "hr_manager")
    row = await WorkspaceService(db).create_question(
        organization_id, user.id, payload.model_dump(exclude_none=True)
    )
    return _question_response(row)


@router.patch("/{organization_id}/hr/questions/{question_id}", response_model=LibraryQuestionResponse)
async def update_library_question(organization_id: str, question_id: str,
                                  payload: LibraryQuestionCreate, request: Request,
                                  db: AsyncSession = Depends(get_db),
                                  user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "hr_manager")
    row = await WorkspaceService(db).update_question(
        organization_id, question_id, payload.model_dump(exclude_none=True)
    )
    return _question_response(row)


@router.delete("/{organization_id}/hr/questions/{question_id}", status_code=204)
async def delete_library_question(organization_id: str, question_id: str, request: Request,
                                  db: AsyncSession = Depends(get_db),
                                  user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "hr_manager")
    await WorkspaceService(db).delete_question(organization_id, question_id)


@router.get("/{organization_id}/hr/frameworks", response_model=list[FrameworkResponse])
async def list_frameworks(organization_id: str, request: Request, db: AsyncSession = Depends(get_db),
                          user: User = Depends(require_verified_user)):
    await get_org_membership(db, organization_id, user, request=request)
    return [_framework_response(row) for row in await WorkspaceService(db).list_frameworks(organization_id)]


@router.post("/{organization_id}/hr/frameworks", response_model=FrameworkResponse, status_code=201)
async def create_framework(organization_id: str, payload: FrameworkCreate, request: Request,
                           db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "hr_manager")
    row = await WorkspaceService(db).create_framework(
        organization_id, user.id, payload.model_dump(exclude_none=True)
    )
    return _framework_response(row)


@router.delete("/{organization_id}/hr/frameworks/{framework_id}", status_code=204)
async def delete_framework(organization_id: str, framework_id: str, request: Request,
                           db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "hr_manager")
    await WorkspaceService(db).delete_framework(organization_id, framework_id)


@router.get("/{organization_id}/hr/interviewers")
async def interviewer_metrics(organization_id: str, request: Request,
                              db: AsyncSession = Depends(get_db),
                              user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "admin")
    return {"interviewers": await WorkspaceService(db).interviewer_metrics(organization_id)}


@router.get("/{organization_id}/analytics")
async def organization_analytics(organization_id: str, request: Request,
                                 db: AsyncSession = Depends(get_db),
                                 user: User = Depends(require_verified_user)):
    membership = await get_org_membership(db, organization_id, user, request=request)
    require_org_role(membership, "admin")
    return await WorkspaceService(db).analytics(organization_id)