"""Coding interview sessions, sandbox execution and evaluation."""
from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.coding_agents import CodingChallengeAgent, CodingEvaluationAgent
from app.core.errors import ConflictError, NotFoundError
from app.domains.coding.sandbox import (
    SandboxRejected,
    SandboxUnavailable,
    get_sandbox,
)
from app.db.models.advanced import CodingSession, CodingSubmission
from app.llm.client import get_openrouter_client
from app.services.metering import record_usage

logger = logging.getLogger(__name__)


def _normalize(output: str) -> str:
    return "\n".join(line.rstrip() for line in output.replace("\r\n", "\n").strip().split("\n"))


class CodingService:
    def __init__(self, db: AsyncSession, llm_client=None):
        self.db = db
        self.llm = llm_client or get_openrouter_client()

    async def create_session(self, *, user_id: str, language: str, role: str,
                             difficulty: str, interview_id: int | None) -> CodingSession:
        challenge = await CodingChallengeAgent(self.llm).generate(
            language=language, role=role, difficulty=difficulty
        )
        session = CodingSession(
            id=str(uuid.uuid4()),
            user_id=user_id,
            interview_id=interview_id,
            language=language,
            challenge={
                **challenge.model_dump(),
                "role": role,
                "difficulty": difficulty,
            },
            status="in_progress",
            code=challenge.starter_code or "",
            started_at=datetime.now(timezone.utc),
        )
        self.db.add(session)
        await self.db.commit()
        await self.db.refresh(session)
        return session

    async def get_session(self, session_id: str) -> CodingSession:
        session = await self.db.get(CodingSession, session_id)
        if session is None:
            raise NotFoundError("Coding session not found")
        return session

    async def save_code(self, session: CodingSession, code: str) -> CodingSession:
        if session.status == "completed":
            raise ConflictError("This coding session is already complete.")
        if len(code.encode()) > 64 * 1024:
            raise ConflictError("Code is larger than 64 KiB.")
        session.code = code
        await self.db.commit()
        await self.db.refresh(session)
        return session

    async def execute(self, session: CodingSession, code: str, custom_input: str | None) -> dict:
        challenge = session.challenge or {}
        tests = [test for test in challenge.get("test_cases", []) if not test.get("hidden")]
        sandbox = get_sandbox()
        results = []
        if custom_input is not None:
            started = time.perf_counter()
            result = await sandbox.run(language=session.language, code=code, stdin_data=custom_input)
            results.append({
                "name": "custom input",
                "passed": result.ok,
                "expected_output": None,
                "actual_output": result.stdout,
                "error": result.stderr if result.stderr else None,
                "runtime_ms": int((time.perf_counter() - started) * 1000),
            })
        else:
            for test in tests[:8]:
                started = time.perf_counter()
                result = await sandbox.run(
                    language=session.language, code=code, stdin_data=test.get("input", "")
                )
                passed = result.ok and _normalize(result.stdout) == _normalize(test.get("expected_output", ""))
                results.append({
                    "name": test.get("name", "sample"),
                    "passed": passed,
                    "expected_output": test.get("expected_output"),
                    "actual_output": result.stdout,
                    "error": result.stderr if result.stderr else None,
                    "runtime_ms": int((time.perf_counter() - started) * 1000),
                })
        await record_usage(self.db, user_id=session.user_id, kind="coding_execution",
                           quantity=len(results), meta={"session_id": session.id})
        return {"session_id": session.id, "results": results}

    async def submit(self, session: CodingSession, code: str, explanation: str | None) -> dict:
        if session.status == "completed":
            existing = (await self.db.execute(
                select(CodingSubmission).where(CodingSubmission.session_id == session.id)
                .order_by(CodingSubmission.created_at.desc()).limit(1)
            )).scalar_one_or_none()
            if existing is not None:
                return _submission_response(existing)

        challenge = session.challenge or {}
        tests = challenge.get("test_cases", [])
        sandbox = get_sandbox()
        results = []
        for test in tests[:20]:
            started = time.perf_counter()
            result = await sandbox.run(
                language=session.language, code=code, stdin_data=test.get("input", "")
            )
            passed = result.ok and _normalize(result.stdout) == _normalize(test.get("expected_output", ""))
            results.append({
                "name": test.get("name", "case"),
                "passed": passed,
                "expected_output": None if test.get("hidden") else test.get("expected_output"),
                "actual_output": None if test.get("hidden") else result.stdout,
                "error": result.stderr[:1000] if result.stderr else None,
                "hidden": bool(test.get("hidden")),
                "runtime_ms": int((time.perf_counter() - started) * 1000),
            })

        evaluation = await CodingEvaluationAgent(self.llm).evaluate(
            challenge={key: value for key, value in challenge.items() if key != "test_cases"} | {
                "test_summary": [
                    {"name": test.get("name"), "hidden": test.get("hidden")} for test in tests
                ]
            },
            language=session.language,
            code=code,
            test_results=results,
            explanation=explanation,
        )

        submission = CodingSubmission(
            id=str(uuid.uuid4()),
            session_id=session.id,
            user_id=session.user_id,
            code=code,
            language=session.language,
            test_results=results,
            execution={
                "tests_total": len(results),
                "tests_passed": sum(1 for result in results if result["passed"]),
            },
            evaluation=evaluation.model_dump(),
            status="evaluated",
        )
        session.code = code
        session.status = "completed"
        session.completed_at = datetime.now(timezone.utc)
        self.db.add(submission)
        await self.db.commit()
        await self.db.refresh(submission)
        await record_usage(self.db, user_id=session.user_id, kind="coding_execution",
                           quantity=len(results), meta={"session_id": session.id, "submit": True})
        from app.services.notifications import dispatch_push, notify

        notification = await notify(
            self.db, user_id=session.user_id, type="evaluation_complete",
            title="Coding submission evaluated",
            body=f"Your submission scored {evaluation.overall_score}/100.",
            data={"coding_session_id": session.id}, sensitive=True,
        )
        await self.db.commit()
        await dispatch_push(self.db, notification)
        return _submission_response(submission)

    async def evaluate_submission(self, *, user_id: str, session_id: str, submission_id: str) -> dict:
        submission = await self.db.get(CodingSubmission, submission_id)
        if submission is None or submission.user_id != user_id:
            raise NotFoundError("Submission not found")
        return submission.evaluation or {}

    async def list_submissions(self, session_id: str) -> list[CodingSubmission]:
        return list((await self.db.execute(
            select(CodingSubmission).where(CodingSubmission.session_id == session_id)
            .order_by(CodingSubmission.created_at.desc())
        )).scalars().all())


def _submission_response(submission: CodingSubmission) -> dict:
    return {
        "id": submission.id,
        "session_id": submission.session_id,
        "status": submission.status,
        "tests": submission.test_results,
        "execution": submission.execution,
        "evaluation": submission.evaluation,
        "created_at": submission.created_at,
    }


def public_challenge(session: CodingSession) -> dict:
    challenge = session.challenge or {}
    return {
        "id": session.id,
        "language": session.language,
        "role": challenge.get("role"),
        "difficulty": challenge.get("difficulty"),
        "status": session.status,
        "title": challenge.get("title", "Coding challenge"),
        "problem_statement": challenge.get("problem_statement", ""),
        "constraints": challenge.get("constraints", []),
        "examples": challenge.get("examples", []),
        "starter_code": challenge.get("starter_code", ""),
        "sample_tests": [
            {"name": test.get("name"), "input": test.get("input"), "expected_output": test.get("expected_output")}
            for test in challenge.get("test_cases", []) if not test.get("hidden")
        ],
        "code": session.code,
        "created_at": session.created_at,
    }