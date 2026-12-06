"""Resume upload, listing, authorized download and lifecycle."""
from __future__ import annotations

import logging
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ConflictError
from app.core.security.audit import record_audit
from app.core.security.deps import client_meta, require_verified_user
from app.core.security.permissions import get_interview_for_user, get_resume_for_user
from app.db.models.identity import User
from app.db.models.interview import Interview, InterviewStatus
from app.db.models.resume import Resume
from app.db.session import get_db
from app.llm.client import OpenRouterClient, get_openrouter_client
from app.schemas.resume import ResumeResponse, ResumeUploadResponse
from app.domains.billing.service import SubscriptionService
from app.services.interview_orchestration import InterviewOrchestrationService
from app.services.resume_parser import extract_resume_text_from_bytes
from app.storage.storage import (
    create_presigned_download_url,
    delete_object,
    file_sha256,
    max_file_size,
    upload_to_minio,
    validate_file,
    validate_resume_bytes,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/resumes", tags=["resumes"])


def _resume_response(resume: Resume, *, include_text: bool = True) -> ResumeResponse:
    return ResumeResponse(
        id=resume.id,
        interview_id=resume.interview_id,
        file_path=resume.file_path,
        raw_text=resume.raw_text if include_text else None,
        filename=resume.filename,
        content_type=resume.content_type,
        size_bytes=resume.size_bytes,
        created_at=resume.created_at,
    )


@router.post("", response_model=ResumeUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    request: Request,
    file: UploadFile = File(..., description="Resume file (PDF, DOCX or TXT)"),
    interview_id: int | None = Form(None, description="Optional interview to associate with"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_verified_user),
    llm_client: OpenRouterClient = Depends(get_openrouter_client),
) -> ResumeUploadResponse:
    interview: Interview | None = None
    if interview_id is not None:
        interview = await get_interview_for_user(db, interview_id, user, request=request)
        if interview.status in (
            InterviewStatus.COMPLETED.value,
            InterviewStatus.EVALUATED.value,
            InterviewStatus.ARCHIVED.value,
            InterviewStatus.CANCELLED.value,
        ):
            raise ConflictError("This interview is already closed.")

    try:
        validate_file(file.filename or "", file.size, file.content_type)
    except HTTPException:
        raise

    limit = max_file_size()
    try:
        content = await file.read(limit + 1)
    except Exception as exc:
        logger.error("Failed to read uploaded resume: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to process uploaded file") from exc
    if len(content) > limit:
        raise HTTPException(status_code=413, detail="File too large.")
    validate_resume_bytes(content, file.filename or "")

    raw_text = extract_resume_text_from_bytes(content, file.filename or "")
    if not raw_text.strip():
        raise HTTPException(
            status_code=422,
            detail="No readable text was found in this resume. Upload a PDF with selectable text, a DOCX, or a UTF-8 TXT file.",
        )

    await SubscriptionService(db).check_storage(user.id, len(content))
    try:
        object_name, _ = upload_to_minio(
            file_bytes=content,
            filename=file.filename or "resume",
            interview_id=interview_id,
            content_type=file.content_type,
            user_id=user.id,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Resume upload to object storage failed: %s", exc)
        raise HTTPException(status_code=503, detail="File storage is unavailable. Please try again.") from exc

    new_resume = Resume(
        user_id=user.id,
        interview_id=interview_id,
        file_path=object_name,
        raw_text=raw_text,
        filename=(file.filename or "resume")[:255],
        content_type=file.content_type,
        size_bytes=len(content),
        sha256=file_sha256(content),
        is_primary=interview_id is None,
    )
    db.add(new_resume)
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        try:
            delete_object(object_name)
        except Exception:
            logger.warning("Could not roll back orphaned object %s", object_name)
        raise
    await db.refresh(new_resume)

    ip, ua = client_meta(request)
    await record_audit(db, action="resume.uploaded", user_id=user.id, resource_type="resume",
                       resource_id=new_resume.id, ip_address=ip, user_agent=ua,
                       meta={"size": len(content), "content_type": file.content_type})
    await db.commit()

    # Generating questions inline keeps the existing UX; when the queue is
    # enabled the same operation runs in a worker and the response reports 0
    # with a job id supplied by the job endpoint.
    question_count = 0
    generation_error: str | None = None
    if interview is not None:
        try:
            orchestration = InterviewOrchestrationService(db, llm_client)
            question_count = await orchestration.generate_questions(interview_id)  # type: ignore[arg-type]
        except Exception as exc:
            logger.error("Question generation failed for interview %s: %s", interview_id, exc, exc_info=True)
            generation_error = str(exc)

    return ResumeUploadResponse(
        message="Resume uploaded successfully",
        resume=_resume_response(new_resume),
        questions_generated=question_count,
        generation_error=generation_error,
    )


@router.get("", response_model=dict)
async def list_resumes(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    interview_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_verified_user),
):
    stmt = select(Resume).where(Resume.user_id == user.id)
    if interview_id is not None:
        await get_interview_for_user(db, interview_id, user)
        stmt = stmt.where(Resume.interview_id == interview_id)
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await db.execute(
        stmt.order_by(Resume.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()
    return {
        "items": [_resume_response(row, include_text=False).model_dump() for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/{resume_id}", response_model=ResumeResponse)
async def get_resume(resume_id: int, db: AsyncSession = Depends(get_db),
                     user: User = Depends(require_verified_user)):
    resume = await get_resume_for_user(db, resume_id, user)
    return _resume_response(resume)


@router.get("/{resume_id}/download")
async def download_resume(resume_id: int, db: AsyncSession = Depends(get_db),
                          user: User = Depends(require_verified_user)):
    resume = await get_resume_for_user(db, resume_id, user)
    settings = get_settings()
    try:
        url = create_presigned_download_url(resume.file_path)
    except Exception as exc:
        logger.error("Could not create a download URL for resume %s: %s", resume_id, exc)
        raise HTTPException(status_code=503, detail="File storage is unavailable.") from exc
    await record_audit(db, action="resume.downloaded", user_id=user.id, resource_type="resume",
                       resource_id=resume.id)
    await db.commit()
    return {
        "url": url,
        "expires_in": settings.RESUME_PRESIGN_TTL_SECONDS,
        "filename": resume.filename,
        "content_type": resume.content_type,
    }


@router.post("/{resume_id}/download-url", include_in_schema=False)
async def download_resume_compat(resume_id: int, db: AsyncSession = Depends(get_db),
                                 user: User = Depends(require_verified_user)):
    return await download_resume(resume_id, db, user)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resume(resume_id: int, db: AsyncSession = Depends(get_db),
                        user: User = Depends(require_verified_user)):
    resume = await get_resume_for_user(db, resume_id, user)
    object_name = resume.file_path
    await db.delete(resume)
    await db.commit()
    other_references = (await db.execute(
        select(func.count(Resume.id)).where(
            Resume.file_path == object_name, Resume.id != resume_id
        )
    )).scalar_one()
    if other_references == 0:
        try:
            delete_object(object_name)
        except Exception as exc:
            # The database record is authoritative; an orphan object is cleaned
            # by the retention job rather than resurrecting a deleted resume.
            logger.warning("Could not delete object %s: %s", object_name, exc)
    await record_audit(db, action="resume.deleted", user_id=user.id, resource_type="resume",
                       resource_id=resume_id)
    await db.commit()


@router.patch("/{resume_id}", response_model=ResumeResponse)
async def associate_resume(resume_id: int, interview_id: int = Query(...),
                           db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_verified_user)):
    resume = await get_resume_for_user(db, resume_id, user)
    interview = await get_interview_for_user(db, interview_id, user)
    if interview.status in (InterviewStatus.COMPLETED.value, InterviewStatus.ARCHIVED.value):
        raise ConflictError("This interview is already closed.")
    resume.interview_id = interview.id
    await record_audit(db, action="resume.associated", user_id=user.id, resource_type="resume",
                       resource_id=resume.id, meta={"interview_id": interview.id})
    await db.commit()
    await db.refresh(resume)
    return _resume_response(resume)