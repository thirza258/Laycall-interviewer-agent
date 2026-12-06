"""Coding interview API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security.audit import record_audit
from app.core.security.deps import require_verified_user
from app.core.security.permissions import get_coding_session_for_user, get_interview_for_user
from app.db.models.advanced import CodingSession
from app.db.models.identity import User
from app.db.session import get_db
from app.domains.billing.service import SubscriptionService
from app.domains.coding.sandbox import SandboxRejected, SandboxUnavailable
from app.domains.coding.service import CodingService, public_challenge
from app.llm.client import OpenRouterClient, get_openrouter_client
from app.schemas.coding import (
    CodingExecuteRequest,
    CodingSessionCreate,
    CodingSessionResponse,
    CodingSubmitRequest,
)

router = APIRouter(prefix="/api/v1/coding", tags=["coding"])


@router.post("/sessions", response_model=CodingSessionResponse, status_code=201)
async def create_session(payload: CodingSessionCreate, request: Request,
                         db: AsyncSession = Depends(get_db),
                         user: User = Depends(require_verified_user),
                         llm: OpenRouterClient = Depends(get_openrouter_client)):
    if payload.interview_id is not None:
        await get_interview_for_user(db, payload.interview_id, user, request=request)
    await SubscriptionService(db).check_feature(user.id, "coding")
    try:
        session = await CodingService(db, llm).create_session(
            user_id=user.id, language=payload.language, role=payload.role,
            difficulty=payload.difficulty, interview_id=payload.interview_id,
        )
    except Exception as exc:
        raise HTTPException(503, "Could not generate a coding challenge right now.") from exc
    await record_audit(db, action="coding.session.created", user_id=user.id,
                       resource_type="coding_session", resource_id=session.id)
    await db.commit()
    return public_challenge(session)


@router.get("/sessions", response_model=dict)
async def list_sessions(db: AsyncSession = Depends(get_db),
                        user: User = Depends(require_verified_user)):
    rows = (await db.execute(
        select(CodingSession).where(CodingSession.user_id == user.id)
        .order_by(CodingSession.created_at.desc()).limit(100)
    )).scalars().all()
    return {"items": [
        {
            "id": row.id,
            "language": row.language,
            "title": (row.challenge or {}).get("title"),
            "role": (row.challenge or {}).get("role"),
            "status": row.status,
            "created_at": row.created_at,
        }
        for row in rows
    ]}


@router.get("/sessions/{session_id}", response_model=CodingSessionResponse)
async def get_session(session_id: str, request: Request, db: AsyncSession = Depends(get_db),
                      user: User = Depends(require_verified_user)):
    session = await get_coding_session_for_user(db, session_id, user, request=request)
    return public_challenge(session)


@router.patch("/sessions/{session_id}", response_model=CodingSessionResponse)
async def save_code(session_id: str, payload: CodingExecuteRequest, request: Request,
                    db: AsyncSession = Depends(get_db),
                    user: User = Depends(require_verified_user)):
    session = await get_coding_session_for_user(db, session_id, user, request=request)
    session = await CodingService(db).save_code(session, payload.code)
    return public_challenge(session)


@router.post("/sessions/{session_id}/execute")
async def execute_code(session_id: str, payload: CodingExecuteRequest, request: Request,
                       db: AsyncSession = Depends(get_db),
                       user: User = Depends(require_verified_user),
                       llm: OpenRouterClient = Depends(get_openrouter_client)):
    session = await get_coding_session_for_user(db, session_id, user, request=request)
    await SubscriptionService(db).check_quota(user.id, "coding_executions_per_month")
    try:
        return await CodingService(db, llm).execute(session, payload.code, payload.custom_input)
    except SandboxUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except SandboxRejected as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/sessions/{session_id}/submit")
async def submit_solution(session_id: str, payload: CodingSubmitRequest, request: Request,
                          db: AsyncSession = Depends(get_db),
                          user: User = Depends(require_verified_user),
                          llm: OpenRouterClient = Depends(get_openrouter_client)):
    session = await get_coding_session_for_user(db, session_id, user, request=request)
    await SubscriptionService(db).check_quota(user.id, "coding_executions_per_month")
    try:
        result = await CodingService(db, llm).submit(session, payload.code, payload.explanation)
    except SandboxUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except SandboxRejected as exc:
        raise HTTPException(400, str(exc)) from exc
    await record_audit(db, action="coding.submitted", user_id=user.id,
                       resource_type="coding_session", resource_id=session.id)
    await db.commit()
    return result


@router.get("/sessions/{session_id}/submissions")
async def submissions(session_id: str, request: Request, db: AsyncSession = Depends(get_db),
                      user: User = Depends(require_verified_user)):
    await get_coding_session_for_user(db, session_id, user, request=request)
    rows = await CodingService(db).list_submissions(session_id)
    return {"items": [
        {
            "id": row.id, "status": row.status, "tests": row.test_results,
            "execution": row.execution, "evaluation": row.evaluation,
            "created_at": row.created_at,
        }
        for row in rows
    ]}