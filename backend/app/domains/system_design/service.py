"""System design sessions."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.system_design import SystemDesignAgent
from app.core.errors import ConflictError, NotFoundError
from app.db.models.advanced import SystemDesignSession
from app.llm.client import get_openrouter_client


class SystemDesignService:
    def __init__(self, db: AsyncSession, llm_client=None):
        self.db = db
        self.llm = llm_client or get_openrouter_client()

    async def create(self, *, user_id: str, problem: str, role: str | None,
                     interview_id: int | None) -> SystemDesignSession:
        session = SystemDesignSession(
            id=str(uuid.uuid4()),
            user_id=user_id,
            interview_id=interview_id,
            problem=problem,
            diagram={"nodes": [], "edges": [], "role": role},
        )
        self.db.add(session)
        await self.db.commit()
        await self.db.refresh(session)
        return session

    async def get(self, session_id: str) -> SystemDesignSession:
        session = await self.db.get(SystemDesignSession, session_id)
        if session is None:
            raise NotFoundError("System design session not found")
        return session

    async def update(self, session: SystemDesignSession, *, diagram: dict | None,
                     notes: str | None) -> SystemDesignSession:
        if session.status == "completed":
            raise ConflictError("This system design session is already complete.")
        if diagram is not None:
            # Keep the role alongside the user's diagram without trusting the
            # client to change ownership metadata stored there.
            existing_meta = {
                key: value for key, value in (session.diagram or {}).items()
                if key in {"role", "asked_questions"}
            }
            session.diagram = {**diagram, **existing_meta}
        if notes is not None:
            session.notes = notes
        await self.db.commit()
        await self.db.refresh(session)
        return session

    async def analyze(self, *, user_id: str, session_id: str) -> dict:
        session = await self.get(session_id)
        if session.user_id != user_id:
            raise NotFoundError("System design session not found")
        analysis = await SystemDesignAgent(self.llm).analyze(
            problem=session.problem, diagram=session.diagram or {}, notes=session.notes
        )
        session.analysis = analysis.model_dump()
        session.status = "completed"
        await self.db.commit()
        return session.analysis

    async def next_question(self, *, user_id: str, session_id: str) -> dict:
        session = await self.get(session_id)
        if session.user_id != user_id:
            raise NotFoundError("System design session not found")
        previous = (session.diagram or {}).get("asked_questions", [])
        result = await SystemDesignAgent(self.llm).next_question(
            problem=session.problem, diagram=session.diagram or {}, notes=session.notes,
            previous=previous,
        )
        diagram = dict(session.diagram or {})
        diagram["asked_questions"] = [*previous, result.question][-50:]
        session.diagram = diagram
        await self.db.commit()
        return result.model_dump()