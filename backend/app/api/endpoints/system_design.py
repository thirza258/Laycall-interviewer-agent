"""System design workspace API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security.audit import record_audit
from app.core.security.deps import require_verified_user
from app.core.security.permissions import get_interview_for_user, get_system_design_for_user
from app.db.models.advanced import SystemDesignSession
from app.db.models.identity import User
from app.db.session import get_db
from app.domains.billing.service import SubscriptionService
from app.domains.system_design.service import SystemDesignService
from app.llm.client import OpenRouterClient, get_openrouter_client
from app.schemas.system_design import (
    SystemDesignSessionCreate,
    SystemDesignSessionResponse,
    SystemDesignUpdate,
)

router = APIRouter(prefix="/api/v1/system-design", tags=["system design"])


def _response(session: SystemDesignSession) -> SystemDesignSessionResponse:
    return SystemDesignSessionResponse(
        id=session.id,
        problem=session.problem,
        role=(session.diagram or {}).get("role"),
        status=session.status,
        diagram=session.diagram or {},
        notes=session.notes,
        analysis=session.analysis,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


@router.post("/sessions", response_model=SystemDesignSessionResponse, status_code=201)
async def create_session(payload: SystemDesignSessionCreate, request: Request,
                         db: AsyncSession = Depends(get_db),
                         user: User = Depends(require_verified_user)):
    if payload.interview_id is not None:
        await get_interview_for_user(db, payload.interview_id, user, request=request)
    await SubscriptionService(db).check_feature(user.id, "system_design")
    session = await SystemDesignService(db).create(
        user_id=user.id, problem=payload.problem, role=payload.role,
        interview_id=payload.interview_id,
    )
    await record_audit(db, action="system_design.created", user_id=user.id,
                       resource_type="system_design_session", resource_id=session.id)
    await db.commit()
    return _response(session)


@router.get("/sessions", response_model=dict)
async def list_sessions(db: AsyncSession = Depends(get_db),
                        user: User = Depends(require_verified_user)):
    rows = (await db.execute(
        select(SystemDesignSession).where(SystemDesignSession.user_id == user.id)
        .order_by(SystemDesignSession.created_at.desc()).limit(100)
    )).scalars().all()
    return {"items": [
        {
            "id": row.id, "problem": row.problem, "status": row.status,
            "score": (row.analysis or {}).get("score"),
            "created_at": row.created_at,
        }
        for row in rows
    ]}


@router.get("/sessions/{session_id}", response_model=SystemDesignSessionResponse)
async def get_session(session_id: str, request: Request, db: AsyncSession = Depends(get_db),
                      user: User = Depends(require_verified_user)):
    return _response(await get_system_design_for_user(db, session_id, user, request=request))


@router.patch("/sessions/{session_id}", response_model=SystemDesignSessionResponse)
async def update_session(session_id: str, payload: SystemDesignUpdate, request: Request,
                         db: AsyncSession = Depends(get_db),
                         user: User = Depends(require_verified_user)):
    session = await get_system_design_for_user(db, session_id, user, request=request)
    diagram = payload.diagram.model_dump() if payload.diagram is not None else None
    session = await SystemDesignService(db).update(session, diagram=diagram, notes=payload.notes)
    return _response(session)


@router.post("/sessions/{session_id}/analyze", response_model=dict)
async def analyze(session_id: str, request: Request, db: AsyncSession = Depends(get_db),
                  user: User = Depends(require_verified_user),
                  llm: OpenRouterClient = Depends(get_openrouter_client)):
    analysis = await SystemDesignService(db, llm).analyze(user_id=user.id, session_id=session_id)
    await record_audit(db, action="system_design.analyzed", user_id=user.id,
                       resource_type="system_design_session", resource_id=session_id)
    await db.commit()
    return analysis


@router.post("/sessions/{session_id}/next-question")
async def next_question(session_id: str, request: Request, db: AsyncSession = Depends(get_db),
                        user: User = Depends(require_verified_user),
                        llm: OpenRouterClient = Depends(get_openrouter_client)):
    return await SystemDesignService(db, llm).next_question(user_id=user.id, session_id=session_id)


@router.delete("/sessions/{session_id}", status_code=204)
async def delete_session(session_id: str, request: Request, db: AsyncSession = Depends(get_db),
                         user: User = Depends(require_verified_user)):
    session = await get_system_design_for_user(db, session_id, user, request=request)
    await db.delete(session)
    await db.commit()