"""Phase 1 security regressions: ownership, token misuse and file handling."""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.core.security.email import memory_outbox
from app.core.security.rate_limit import rate_limiter
from app.core.security.tokens import create_access_token
from app.db.models.identity import User, UserSession
from app.db.models.interview import Interview
from app.db.models.resume import Resume

VALID_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


@pytest_asyncio.fixture(autouse=True)
async def clear_rate_limits():
    await rate_limiter.clear()
    yield
    await rate_limiter.clear()


async def register(client, *, email: str, password: str = "StrongPass123!", native: bool = True):
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": "Other User"},
        headers={"X-Client": "native"} if native else {},
    )
    assert response.status_code == 201, response.text
    return response.json()


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


class TestAuthentication:
    async def test_registration_is_immediately_usable_without_email_verification(
        self, anonymous_client
    ):
        registration = await register(
            anonymous_client, email=f"instant-{uuid.uuid4().hex[:8]}@example.com"
        )
        assert registration["user"]["email_verified"] is True
        response = await anonymous_client.get(
            "/api/v1/interviews", headers=bearer(registration["access_token"])
        )
        assert response.status_code == 200

    async def test_anonymous_cannot_read_private_resources(self, anonymous_client):
        for path in (
            "/api/v1/interviews",
            "/api/v1/resumes",
            "/api/v1/users/me",
            "/api/v1/jobs",
            "/api/v1/coaching/plans",
            "/api/v1/career/roadmaps",
            "/api/v1/assessments",
        ):
            response = await anonymous_client.get(path)
            assert response.status_code == 401, path

    async def test_expired_access_token_is_rejected(self, test_client, test_user, db_session):
        session = (await db_session.execute(
            select(UserSession).where(UserSession.user_id == test_user.id)
        )).scalar_one()
        expired = create_access_token(
            user_id=test_user.id, session_id=session.id, ttl_minutes=-1
        )
        response = await test_client.get("/api/v1/users/me", headers=bearer(expired))
        assert response.status_code == 401

    async def test_refresh_rotation_and_reuse_detection(self, anonymous_client):
        registration = await register(anonymous_client, email=f"rotate-{uuid.uuid4().hex[:8]}@example.com")
        refresh_token = registration["refresh_token"]
        assert refresh_token

        first = await anonymous_client.post(
            "/api/v1/auth/refresh", json={"refresh_token": refresh_token},
            headers={"X-Client": "native"},
        )
        assert first.status_code == 200
        rotated = first.json()["refresh_token"]
        assert rotated != refresh_token

        replay = await anonymous_client.post(
            "/api/v1/auth/refresh", json={"refresh_token": refresh_token},
            headers={"X-Client": "native"},
        )
        assert replay.status_code == 401

        # Reuse revokes the whole rotation family, including the newest token.
        family = await anonymous_client.post(
            "/api/v1/auth/refresh", json={"refresh_token": rotated},
            headers={"X-Client": "native"},
        )
        assert family.status_code == 401

    async def test_refresh_rejects_foreign_origin(self, anonymous_client):
        response = await anonymous_client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "irrelevant"},
            headers={"Origin": "https://evil.example"},
        )
        assert response.status_code == 403

    async def test_password_reset_token_is_single_use_and_revokes_sessions(self, anonymous_client):
        email = f"reset-{uuid.uuid4().hex[:8]}@example.com"
        registration = await register(anonymous_client, email=email)
        response = await anonymous_client.post("/api/v1/auth/password-reset/request", json={"email": email})
        assert response.status_code in (200, 202)

        message = next(item for item in reversed(memory_outbox.messages) if item["to"] == email)
        token = re.search(r"token=([A-Za-z0-9_\-]+)", message["text"]).group(1)

        confirm = await anonymous_client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": token, "new_password": "NewStrongPass123!"},
        )
        assert confirm.status_code == 200

        reuse = await anonymous_client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": token, "new_password": "AnotherStrong123!"},
        )
        assert reuse.status_code == 401

        old_session = await anonymous_client.get(
            "/api/v1/users/me", headers=bearer(registration["access_token"])
        )
        assert old_session.status_code == 401

        old_login = await anonymous_client.post(
            "/api/v1/auth/login", json={"email": email, "password": "StrongPass123!"}
        )
        assert old_login.status_code == 401
        new_login = await anonymous_client.post(
            "/api/v1/auth/login", json={"email": email, "password": "NewStrongPass123!"}
        )
        assert new_login.status_code == 200

    async def test_login_failures_are_rate_limited(self, anonymous_client):
        email = f"brute-{uuid.uuid4().hex[:8]}@example.com"
        await register(anonymous_client, email=email)
        statuses = []
        for _ in range(7):
            response = await anonymous_client.post(
                "/api/v1/auth/login", json={"email": email, "password": "WrongPassword123!"}
            )
            statuses.append(response.status_code)
        assert 429 in statuses

    async def test_weak_password_is_rejected(self, anonymous_client):
        response = await anonymous_client.post(
            "/api/v1/auth/register",
            json={"email": f"weak-{uuid.uuid4().hex[:8]}@example.com",
                  "password": "password", "display_name": "Weak"},
        )
        assert response.status_code == 422

    async def test_duplicate_email_is_rejected(self, anonymous_client):
        email = f"dupe-{uuid.uuid4().hex[:8]}@example.com"
        await register(anonymous_client, email=email)
        response = await anonymous_client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "StrongPass123!", "display_name": "Again"},
        )
        assert response.status_code == 409


class TestResourceOwnership:
    async def test_cross_user_interview_access_is_hidden(self, test_client, anonymous_client):
        created = await test_client.post(
            "/api/v1/interviews", json={"job_description": "A backend role with Python and PostgreSQL."}
        )
        assert created.status_code == 201
        interview_id = created.json()["id"]

        other = await register(anonymous_client, email=f"other-{uuid.uuid4().hex[:8]}@example.com")
        headers = bearer(other["access_token"])

        assert (await test_client.get(f"/api/v1/interviews/{interview_id}", headers=headers)).status_code == 404
        assert (await test_client.get(f"/api/v1/interviews/{interview_id}/results", headers=headers)).status_code == 404
        assert (await test_client.post(
            f"/api/v1/interviews/{interview_id}/answers",
            headers=headers, json={"question_id": 1, "answer": "My answer."},
        )).status_code == 404
        listed = await test_client.get("/api/v1/interviews", headers=headers)
        assert listed.status_code == 200
        assert all(item["id"] != interview_id for item in listed.json()["items"])

    async def test_cross_user_resume_access_is_hidden(self, test_client, anonymous_client, db_session, test_user):
        interview = Interview(user_id=test_user.id, status="in_progress")
        db_session.add(interview)
        await db_session.flush()
        resume = Resume(
            user_id=test_user.id, interview_id=interview.id,
            file_path="resumes/test/doc.pdf", raw_text="secret resume text",
        )
        db_session.add(resume)
        await db_session.commit()

        other = await register(anonymous_client, email=f"resume-{uuid.uuid4().hex[:8]}@example.com")
        headers = bearer(other["access_token"])
        assert (await test_client.get(f"/api/v1/resumes/{resume.id}", headers=headers)).status_code == 404
        assert (await test_client.get(f"/api/v1/resumes/{resume.id}/download", headers=headers)).status_code == 404

        with patch("app.api.endpoints.resumes.create_presigned_download_url",
                   return_value="https://minio.local/signed?expires=1") as presign:
            own = await test_client.get(f"/api/v1/resumes/{resume.id}/download")
        assert own.status_code == 200
        assert own.json()["url"].startswith("https://minio.local/")
        presign.assert_called_once_with("resumes/test/doc.pdf")

    async def test_anonymous_resume_download_is_denied(self, anonymous_client):
        response = await anonymous_client.get("/api/v1/resumes/1/download")
        assert response.status_code == 401

    async def test_deleted_interview_is_gone(self, test_client):
        created = await test_client.post(
            "/api/v1/interviews", json={"job_description": "A data role using SQL and Python."}
        )
        interview_id = created.json()["id"]
        assert (await test_client.delete(f"/api/v1/interviews/{interview_id}")).status_code == 204
        assert (await test_client.get(f"/api/v1/interviews/{interview_id}")).status_code == 404

    async def test_search_cannot_widen_ownership_scope(self, test_client, anonymous_client):
        created = await test_client.post(
            "/api/v1/interviews", json={"job_description": "A platform role using Python and SQL."}
        )
        assert created.status_code == 201
        response = await test_client.get(
            "/api/v1/interviews", params={"search": "' OR 1=1 --"}
        )
        assert response.status_code == 200
        assert response.json()["total"] == 0

        other = await register(anonymous_client, email=f"search-{uuid.uuid4().hex[:8]}@example.com")
        other_view = await test_client.get(
            "/api/v1/interviews",
            params={"search": "' OR 1=1 --"}, headers=bearer(other["access_token"]),
        )
        assert other_view.status_code == 200
        assert other_view.json()["total"] == 0


class TestUploadSecurity:
    async def test_executable_disguised_as_pdf_is_rejected(self, test_client):
        response = await test_client.post(
            "/api/v1/resumes",
            files={"file": ("resume.pdf", b"MZ\x90\x00malicious", "application/pdf")},
        )
        assert response.status_code == 400

    async def test_oversized_resume_is_rejected(self, test_client):
        from app.core.config import get_settings
        settings = get_settings()
        original = settings.MAX_RESUME_SIZE_MB
        settings.MAX_RESUME_SIZE_MB = 1
        try:
            response = await test_client.post(
                "/api/v1/resumes",
                files={"file": ("resume.pdf", b"%PDF-1.4\n" + b"A" * (1024 * 1024 + 10), "application/pdf")},
            )
        finally:
            settings.MAX_RESUME_SIZE_MB = original
        assert response.status_code == 413

    async def test_invalid_pdf_signature_is_rejected(self, test_client):
        response = await test_client.post(
            "/api/v1/resumes",
            files={"file": ("resume.pdf", b"not a pdf at all", "application/pdf")},
        )
        assert response.status_code == 400

    async def test_path_traversal_filename_is_rejected(self, test_client):
        response = await test_client.post(
            "/api/v1/resumes",
            files={"file": ("../../etc/passwd.pdf", VALID_PDF, "application/pdf")},
        )
        assert response.status_code == 400


class TestTenantIsolation:
    async def test_other_organization_is_invisible(self, test_client, anonymous_client):
        created = await test_client.post(
            "/api/v1/organizations", json={"name": "Alpha Org"}
        )
        assert created.status_code == 201, created.text
        org_id = created.json()["id"]

        other = await register(anonymous_client, email=f"tenant-{uuid.uuid4().hex[:8]}@example.com")
        headers = bearer(other["access_token"])
        for path in (
            f"/api/v1/organizations/{org_id}",
            f"/api/v1/organizations/{org_id}/members",
            f"/api/v1/organizations/{org_id}/hr/templates",
            f"/api/v1/organizations/{org_id}/analytics",
        ):
            response = await test_client.get(path, headers=headers)
            assert response.status_code == 404, (path, response.text)
        assert (await test_client.get("/api/v1/organizations", headers=headers)).json() == []

    async def test_manager_role_cannot_assign_admin(self, test_client, anonymous_client):
        org = (await test_client.post("/api/v1/organizations", json={"name": "Role Org"})).json()
        invite = await test_client.post(
            f"/api/v1/organizations/{org['id']}/invitations",
            json={"email": f"manager-{uuid.uuid4().hex[:8]}@example.com", "role": "hr_manager"},
        )
        # The invite target is a fresh user; create that user with the invited email.
        email = invite.json()["email"]
        manager = await register(anonymous_client, email=email)
        messages = [m for m in memory_outbox.messages if m["to"] == email and "Join" in m["subject"]]
        token = re.search(r"token=([A-Za-z0-9_\-]+)", messages[-1]["text"]).group(1)
        joined = await anonymous_client.post(
            "/api/v1/organizations/join", json={"token": token}, headers=bearer(manager["access_token"])
        )
        assert joined.status_code == 200, joined.text

        target = await register(anonymous_client, email=f"target-{uuid.uuid4().hex[:8]}@example.com")
        # Owner can invite; manager cannot grant admin.
        response = await test_client.patch(
            f"/api/v1/organizations/{org['id']}/members/{target['user']['id']}",
            json={"role": "admin"}, headers=bearer(manager["access_token"]),
        )
        assert response.status_code == 404 or response.status_code == 403