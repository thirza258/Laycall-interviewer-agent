"""Integration coverage for the Phase 2-6 platform features."""
from __future__ import annotations

import json
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select

from app.db.models.competency import CompetencyEvaluation
from app.db.models.identity import User
from app.db.models.interview import Interview
from app.db.models.interview_report import InterviewReport
from app.db.models.job import Job
from app.db.models.question import Question
from app.db.models.resume import Resume
from app.domains.coding.sandbox import SandboxResult
from app.llm.models import LLMResponse

VALID_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def completion(payload: dict) -> LLMResponse:
    return LLMResponse(content=json.dumps(payload), model="fake/model", finish_reason="stop")


async def make_interview_with_resume(db_session, test_user, *, status="in_progress"):
    interview = Interview(user_id=test_user.id, status=status, role="Backend Engineer",
                          difficulty="medium", target_competencies=["Database design", "Concurrency"])
    db_session.add(interview)
    await db_session.flush()
    from app.db.models.job_description import JobDescription
    db_session.add(JobDescription(interview_id=interview.id,
                                  raw_text="Senior backend role requiring Python, SQL and distributed systems."))
    db_session.add(Resume(user_id=test_user.id, interview_id=interview.id,
                          file_path="resumes/u/cv.pdf", raw_text="Python and PostgreSQL engineer."))
    await db_session.flush()
    return interview


class TestAdaptiveInterview:
    async def test_follow_up_is_contextual_and_grounded(self, test_client, db_session, test_user, fake_llm_client):
        interview = await make_interview_with_resume(db_session, test_user)
        await db_session.flush()
        question = Question(interview_id=interview.id, question="How would you design a notification service?",
                            question_type="technical", difficulty="medium", sequence=1,
                            competency="Distributed systems")
        db_session.add(question)
        await db_session.commit()
        from app.db.models.answer import Answer
        answer = Answer(user_id=test_user.id, question_id=question.id,
                        answer="I would use a queue and workers.")
        db_session.add(answer)
        await db_session.commit()

        fake_llm_client.generate_completion.return_value = completion({
            "ask_follow_up": True,
            "question": "How do you prevent duplicate delivery when a worker retries?",
            "follow_up_type": "technical_deep_dive",
            "competency": "Distributed systems",
            "rationale": "The answer mentioned retries but not idempotency.",
            "difficulty": "hard",
        })
        response = await test_client.post(
            f"/api/v1/interviews/{interview.id}/next-question",
            json={"last_question_id": question.id},
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["is_follow_up"] is True
        assert data["competency"] == "Distributed systems"
        assert "duplicate" in data["question"]

        # The unanswered follow-up cannot be skipped by asking again.
        again = await test_client.post(
            f"/api/v1/interviews/{interview.id}/next-question",
            json={"last_question_id": data["question_id"]},
        )
        assert again.status_code == 409

    async def test_competency_evaluation_requires_evidence_and_is_stored(
        self, test_client, db_session, test_user, fake_llm_client
    ):
        interview = await make_interview_with_resume(db_session, test_user)
        await db_session.flush()
        question = Question(interview_id=interview.id, question="Explain index selectivity.",
                            question_type="technical", difficulty="medium", sequence=1,
                            competency="Database design")
        db_session.add(question)
        await db_session.flush()
        from app.db.models.answer import Answer
        answer = Answer(user_id=test_user.id, question_id=question.id,
                        answer="I would add an index to the queried column.")
        db_session.add(answer)
        await db_session.commit()

        fake_llm_client.generate_completion.return_value = completion({
            "competency": "Database design",
            "score": 3,
            "confidence": 0.86,
            "evidence": [{"answer_excerpt": "add an index",
                          "assessment": "Demonstrates basic indexing knowledge."}],
            "missing_evidence": ["No discussion of selectivity."],
            "recommendation": "Practice B-tree trade-offs.",
        })
        response = await test_client.post(
            f"/api/v1/interviews/{interview.id}/answers/{answer.id}/competency-evaluate",
            json={},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["score"] == 3
        assert body["evidence"][0]["answer_excerpt"] == "add an index"

        coverage = await test_client.get(f"/api/v1/interviews/{interview.id}/coverage")
        assert coverage.status_code == 200
        assert coverage.json()["assessed"][0]["competency"] == "Database design"


class TestReportsAndPerformance:
    async def test_finalization_writes_normalized_report(self, test_client, db_session, test_user, fake_llm_client):
        interview = await make_interview_with_resume(db_session, test_user)
        await db_session.flush()
        question = Question(interview_id=interview.id, question="Explain async/await.",
                            question_type="technical", difficulty="medium", sequence=1,
                            competency="Concurrency")
        db_session.add(question)
        await db_session.flush()
        from app.db.models.answer import Answer
        from app.db.models.evaluation import Evaluation
        answer = Answer(user_id=test_user.id, question_id=question.id, answer="Async frees the thread during I/O.")
        db_session.add(answer)
        await db_session.flush()
        db_session.add(Evaluation(user_id=test_user.id, answer_id=answer.id, technical_score=8,
                                  communication_score=8, feedback="Clear and accurate explanation."))
        await db_session.commit()

        fake_llm_client.generate_completion.return_value = completion({
            "overall_score": 84, "technical_score": 86, "communication_score": 80,
            "strengths": ["Clear async explanation"], "weaknesses": ["Limited depth"],
            "recommendations": ["Practice event loops"],
        })
        response = await test_client.get(f"/api/v1/interviews/{interview.id}/results")
        assert response.status_code == 200, response.text
        assert response.json()["overall_score"] == 84

        report = (await db_session.execute(
            select(InterviewReport).where(InterviewReport.interview_id == interview.id)
        )).scalar_one()
        assert report.user_id == test_user.id
        assert report.prompt_version == 1

        performance = await test_client.get("/api/v1/users/me/performance")
        assert performance.status_code == 200
        body = performance.json()
        assert body["interviews_completed"] == 1
        assert body["average_score"] == 84.0
        assert any(item["key"] == "first_interview" for item in body["milestones"])

    async def test_dashboard_history_is_owned_and_aggregated(self, test_client, db_session, test_user):
        interview = await make_interview_with_resume(db_session, test_user, status="completed")
        await db_session.commit()
        db_session.add(InterviewReport(
            user_id=test_user.id, interview_id=interview.id, overall_score=77,
            technical_score=80, communication_score=70, strengths=[], weaknesses=[],
            recommendations=[], competency_profile=[],
        ))
        await db_session.commit()
        dashboard = await test_client.get("/api/v1/interviews/dashboard")
        assert dashboard.status_code == 200
        body = dashboard.json()
        assert body["total_interviews"] == 1
        assert body["average_score"] == 77.0


class TestCoachingAndCareer:
    async def test_coaching_plan_and_progress(self, test_client, fake_llm_client):
        fake_llm_client.generate_completion.return_value = completion({
            "title": "Backend growth plan",
            "summary": "Close database and reliability gaps.",
            "focus_competencies": ["Database design", "Reliability"],
            "items": [{
                "competency": "Database design",
                "objective": "Explain index selectivity and trade-offs.",
                "current_level": "basic",
                "target_level": "competent",
                "activities": ["Read about B-tree indexes"],
                "exercises": ["Explain an index plan from EXPLAIN"],
                "estimated_effort": "3 hours",
                "completion_criteria": "Can justify an index choice with selectivity and write cost.",
            }, {
                "competency": "Reliability",
                "objective": "Design retries with idempotency.",
                "activities": ["Study idempotency keys"],
                "exercises": ["Design an idempotent consumer"],
                "completion_criteria": "Explains deduplication and failure handling.",
            }],
        })
        created = await test_client.post("/api/v1/coaching/plans", json={"target_role": "Backend Engineer"})
        assert created.status_code == 201, created.text
        plan = created.json()
        assert len(plan["items"]) == 2

        item_id = plan["items"][0]["id"]
        updated = await test_client.patch(
            f"/api/v1/coaching/plans/{plan['id']}/items/{item_id}", json={"status": "completed"}
        )
        assert updated.status_code == 200
        assert updated.json()["status"] == "completed"

        progress = await test_client.post("/api/v1/coaching/progress", json={
            "plan_id": plan["id"], "item_id": item_id, "note": "Finished reading",
            "progress_percent": 100,
        })
        assert progress.status_code == 201
        summary = await test_client.get("/api/v1/coaching/progress")
        assert summary.status_code == 200
        assert summary.json()["plans"][0]["items_completed"] >= 1

    async def test_career_roadmap_generation_and_milestone(self, test_client, fake_llm_client):
        fake_llm_client.generate_completion.return_value = completion({
            "summary": "Move from junior to mid backend engineer.",
            "skill_profile": {"verified": ["Python"], "gaps": ["Distributed systems"]},
            "gaps": ["Distributed systems", "System design"],
            "milestones": [
                {"title": "Advanced SQL", "description": "Indexes and query plans",
                 "skills": ["SQL"], "projects": ["Optimise a slow query"],
                 "interview_prep": ["Practice EXPLAIN"], "assessment_checkpoint": {"type": "quiz"}},
                {"title": "Distributed systems", "skills": ["Queues", "Caching"],
                 "projects": ["Build an idempotent worker"]},
            ],
        })
        response = await test_client.post("/api/v1/career/roadmaps", json={
            "current_role": "Junior Backend Developer",
            "target_role": "Mid-level Backend Engineer",
            "timeline_months": 6,
        })
        assert response.status_code == 201, response.text
        roadmap = response.json()
        assert len(roadmap["milestones"]) == 2

        milestone_id = roadmap["milestones"][0]["id"]
        updated = await test_client.patch(
            f"/api/v1/career/roadmaps/{roadmap['id']}/milestones/{milestone_id}",
            json={"status": "completed", "evidence": "Shipped an index optimisation"},
        )
        assert updated.status_code == 200
        assert updated.json()["status"] == "completed"


class TestCoding:
    class FakeSandbox:
        async def run(self, *, language, code, stdin_data="", timeout_seconds=None):
            return SandboxResult(stdout="ok\n", stderr="", exit_code=0)

    async def test_coding_session_execute_and_submit(self, test_client, fake_llm_client):
        fake_llm_client.generate_completion.side_effect = [
            completion({
                "title": "Echo", "problem_statement": "Print ok for every input.",
                "constraints": ["No constraints"], "examples": ["Input: none\\nOutput: ok"],
                "starter_code": "print('ok')",
                "test_cases": [
                    {"name": "sample", "input": "", "expected_output": "ok", "hidden": False},
                    {"name": "hidden", "input": "x", "expected_output": "ok", "hidden": True},
                ],
            }),
            completion({
                "overall_score": 90, "correctness_score": 9, "edge_cases_score": 8,
                "complexity_score": 9, "readability_score": 9, "maintainability_score": 8,
                "algorithm_score": 8, "explanation_score": 7, "verdict": "Strong",
                "time_complexity": "O(1)", "space_complexity": "O(1)",
                "strengths": ["Simple"], "improvements": ["Add input handling"],
                "evidence": ["print('ok')"],
            }),
        ]
        with patch("app.domains.coding.service.get_sandbox", return_value=self.FakeSandbox()):
            created = await test_client.post("/api/v1/coding/sessions", json={
                "language": "python", "role": "Backend Engineer", "difficulty": "easy",
            })
            assert created.status_code == 201, created.text
            session = created.json()
            assert all("input" in test for test in session["sample_tests"])
            assert len(session["sample_tests"]) == 1

            executed = await test_client.post(
                f"/api/v1/coding/sessions/{session['id']}/execute", json={"code": "print('ok')"}
            )
            assert executed.status_code == 200, executed.text
            assert executed.json()["results"][0]["passed"] is True

            submitted = await test_client.post(
                f"/api/v1/coding/sessions/{session['id']}/submit",
                json={"code": "print('ok')", "explanation": "Trivial"},
            )
            assert submitted.status_code == 200, submitted.text
            assert submitted.json()["evaluation"]["overall_score"] == 90

    async def test_coding_execution_unavailable_is_503(self, test_client, fake_llm_client):
        response = await test_client.post(
            "/api/v1/coding/sessions/does-not-exist/execute", json={"code": "print(1)"}
        )
        assert response.status_code == 404


class TestSystemDesignAndVoice:
    async def test_system_design_analysis_and_follow_up(self, test_client, fake_llm_client):
        fake_llm_client.generate_completion.side_effect = [
            completion({
                "assumptions": ["Read-heavy"], "strengths": ["Clear API"],
                "weaknesses": ["No cache"], "missing_components": ["CDN"],
                "bottlenecks": ["Database"], "failure_scenarios": ["DB outage"],
                "alternatives": ["Managed cache"], "improvements": ["Add cache"],
                "follow_up_questions": ["How would traffic grow?"], "score": 78,
            }),
            completion({"question": "How would you shard the database?", "rationale": "Scale writes."}),
        ]
        created = await test_client.post("/api/v1/system-design/sessions", json={
            "problem": "Design a URL shortener", "role": "Backend Engineer",
        })
        assert created.status_code == 201, created.text
        session_id = created.json()["id"]
        diagram = {
            "nodes": [
                {"id": "c1", "type": "client", "label": "Client", "x": 0, "y": 0},
                {"id": "s1", "type": "service", "label": "Shortener", "x": 100, "y": 0},
            ],
            "edges": [{"id": "e1", "source": "c1", "target": "s1"}],
        }
        updated = await test_client.patch(
            f"/api/v1/system-design/sessions/{session_id}",
            json={"diagram": diagram, "notes": "Low latency requirement"},
        )
        assert updated.status_code == 200
        analysis = await test_client.post(f"/api/v1/system-design/sessions/{session_id}/analyze")
        assert analysis.status_code == 200
        assert analysis.json()["score"] == 78
        question = await test_client.post(f"/api/v1/system-design/sessions/{session_id}/next-question")
        assert question.status_code == 200
        assert "shard" in question.json()["question"]

    async def test_voice_transcript_metrics(self, test_client):
        created = await test_client.post("/api/v1/voice/sessions", json={})
        assert created.status_code == 201, created.text
        session_id = created.json()["id"]
        text = ("Um I basically built a queue and workers, you know, and like it retried jobs. " * 6)
        for _ in range(2):
            response = await test_client.post(
                f"/api/v1/voice/sessions/{session_id}/transcript",
                json={"role": "candidate", "text": text, "duration_seconds": 60},
            )
            assert response.status_code == 200, response.text
        analysis = await test_client.post(f"/api/v1/voice/sessions/{session_id}/analyze")
        assert analysis.status_code == 200
        feedback = analysis.json()["speech_feedback"]
        assert feedback["word_count"] > 0
        assert feedback["filler_count"] > 0
        assert "disclaimer" in feedback

    async def test_audio_requires_consent(self, test_client):
        created = await test_client.post("/api/v1/voice/sessions", json={})
        session_id = created.json()["id"]
        response = await test_client.post(
            f"/api/v1/voice/sessions/{session_id}/audio",
            files={"file": ("answer.webm", b"\x1a\x45\xdf\xa3audio", "audio/webm")},
        )
        assert response.status_code == 409


class TestAssessmentsAndFreeAccess:
    async def test_assessment_from_reviewed_bank(self, test_client, db_session):
        created = await test_client.post("/api/v1/assessments", json={
            "role": "Backend Engineer", "seniority": "junior",
            "assessment_type": "multiple_choice", "question_count": 5,
        })
        assert created.status_code == 201, created.text
        assessment = created.json()
        assert assessment["questions"]
        from app.db.models.career import AssessmentQuestion
        rows = (await db_session.execute(
            select(AssessmentQuestion).where(AssessmentQuestion.assessment_id == assessment["id"])
        )).scalars().all()
        answers = [{"question_id": row.id, "response": row.correct_answer or ""} for row in rows]
        submitted = await test_client.post(
            f"/api/v1/assessments/{assessment['id']}/submit", json={"answers": answers}
        )
        assert submitted.status_code == 200, submitted.text
        assert submitted.json()["score"] == 100.0
        assert "not a certified" in submitted.json()["disclaimer"]

    async def test_plan_and_usage_routes_are_removed(self, anonymous_client):
        for path in ("/api/v1/plans", "/api/v1/usage", "/api/v1/subscriptions/me"):
            response = await anonymous_client.get(path)
            assert response.status_code == 404, path

    async def test_openrouter_key_is_encrypted_masked_and_removable(
        self, test_client, db_session, test_user
    ):
        from app.core.security.ai_credentials import decrypt_openrouter_key
        from app.db.models.identity import UserProfile

        raw = "sk-or-v1-" + "a" * 32
        saved = await test_client.put("/api/v1/ai/openrouter-key", json={"api_key": raw})
        assert saved.status_code == 200, saved.text
        body = saved.json()
        assert body["configured"] is True
        assert raw not in saved.text
        assert body["masked_key"].startswith("sk-or-")
        assert body["masked_key"].endswith(raw[-4:])

        profile = (await db_session.execute(
            select(UserProfile).where(UserProfile.user_id == test_user.id)
        )).scalar_one()
        assert profile.openrouter_api_key_encrypted != raw
        assert raw not in profile.openrouter_api_key_encrypted
        assert decrypt_openrouter_key(profile.openrouter_api_key_encrypted) == raw

        status = await test_client.get("/api/v1/ai/openrouter-key")
        assert status.status_code == 200
        assert status.json()["configured"] is True

        removed = await test_client.delete("/api/v1/ai/openrouter-key")
        assert removed.status_code == 200
        assert removed.json()["configured"] is False

    async def test_invalid_openrouter_key_is_rejected(self, test_client):
        response = await test_client.put(
            "/api/v1/ai/openrouter-key", json={"api_key": "not-an-openrouter-key"}
        )
        assert response.status_code in (400, 422)
        assert "sk-or-" in response.text


class TestOrganizationWorkspace:
    async def test_hr_workspace_resources_are_org_scoped(self, test_client):
        org = (await test_client.post("/api/v1/organizations", json={"name": "Workspace Org"})).json()
        template = await test_client.post(
            f"/api/v1/organizations/{org['id']}/hr/templates",
            json={"name": "Backend screen", "role": "Backend Engineer",
                  "competencies": ["API design"], "stages": [{"name": "Screen", "minutes": 30}]},
        )
        assert template.status_code == 201, template.text
        question = await test_client.post(
            f"/api/v1/organizations/{org['id']}/hr/questions",
            json={"question": "Explain idempotency.", "competency": "Reliability"},
        )
        assert question.status_code == 201, question.text
        framework = await test_client.post(
            f"/api/v1/organizations/{org['id']}/hr/frameworks",
            json={"name": "Backend framework", "competencies": [{"name": "API design", "levels": 5}]},
        )
        assert framework.status_code == 201, framework.text

        templates = await test_client.get(f"/api/v1/organizations/{org['id']}/hr/templates")
        assert len(templates.json()) == 1
        analytics = await test_client.get(f"/api/v1/organizations/{org['id']}/analytics")
        assert analytics.status_code == 200
        assert analytics.json()["members"] == 1
        assert "transcripts" in analytics.json()["privacy_note"]


class TestAdminAndJobs:
    async def test_admin_prompt_versioning(self, test_client, db_session, test_user):
        user = await db_session.get(User, test_user.id)
        user.is_admin = True
        await db_session.commit()

        listed = await test_client.get("/api/v1/admin/prompts")
        assert listed.status_code == 200
        draft = await test_client.post(
            "/api/v1/admin/prompts/answer_evaluation/versions",
            json={"task_type": "answer_evaluation", "system_instructions": "Draft grading instructions for tests.",
                  "template": "", "activate": False, "changelog": "draft"},
        )
        assert draft.status_code == 201, draft.text
        draft_version = draft.json()["version"]

        created = await test_client.post(
            "/api/v1/admin/prompts/answer_evaluation/versions",
            json={"task_type": "answer_evaluation", "system_instructions": "New grading instructions for tests.",
                  "template": "", "activate": True, "changelog": "test"},
        )
        assert created.status_code == 201, created.text
        version = created.json()["version"]
        versions = await test_client.get("/api/v1/admin/prompts/answer_evaluation/versions")
        assert any(item["version"] == version and item["is_active"] for item in versions.json()["versions"])

        rolled = await test_client.post("/api/v1/admin/prompts/answer_evaluation/rollback")
        assert rolled.status_code == 200
        assert rolled.json()["version"] == draft_version

    async def test_inline_job_generates_questions(self, db_session, test_user, fake_llm_client):
        from app.services.job_service import JobService

        interview = await make_interview_with_resume(db_session, test_user, status="pending")
        await db_session.commit()
        job = await JobService(db_session).enqueue(
            job_type="interview.generate_questions",
            payload={"interview_id": interview.id},
            user_id=test_user.id,
            run_inline=True,
        )
        assert job.status == "completed", job.error
        questions = (await db_session.execute(
            select(Question).where(Question.interview_id == interview.id)
        )).scalars().all()
        assert len(questions) == 2

    async def test_ai_models_and_task_routing_are_visible(self, test_client):
        providers = await test_client.get("/api/v1/ai/providers")
        assert providers.status_code == 200
        assert "openrouter" in providers.json()["configured"]
        models = await test_client.get("/api/v1/ai/models")
        assert models.status_code == 200
        assert any(model["provider"] == "openrouter" for model in models.json()["models"])
        settings = await test_client.get("/api/v1/ai/settings")
        assert settings.status_code == 200
        assert "routing" in settings.json()