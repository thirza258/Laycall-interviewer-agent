"""Secure resume validation and object storage."""
from __future__ import annotations

import hashlib
import io
import logging
import mimetypes
import uuid
import zipfile
from pathlib import Path

from fastapi import HTTPException

from app.core.config import get_settings
from app.core.minio_client import MinIOClient

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}
ALLOWED_CONTENT_TYPES = {
    ".pdf": {"application/pdf"},
    ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    ".txt": {"text/plain"},
}
# Executable and scripting signatures must never be accepted, whatever the
# extension or declared MIME type says.
EXECUTABLE_SIGNATURES = (
    b"MZ",             # PE / DOS executable
    b"\x7fELF",        # ELF
    b"\xca\xfe\xba\xbe",  # Mach-O fat
    b"\xcf\xfa\xed\xfe",  # Mach-O 64
    b"\xfe\xed\xfa\xcf",  # Mach-O 64 big endian
    b"#!",             # script shebang
)
EICAR_SIGNATURE = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR"
MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_DOCX_ENTRIES = 2000
MAX_COMPRESSION_RATIO = 200


def _settings():
    return get_settings()


def max_file_size() -> int:
    return _settings().MAX_RESUME_SIZE_MB * 1024 * 1024


def validate_file(filename: str, file_size: int | None, content_type: str | None) -> None:
    """Validate extension, declared size and MIME type before reading bytes."""
    if not filename:
        raise HTTPException(400, "A filename is required.")
    safe_name = Path(filename).name
    if safe_name != filename or ".." in filename:
        raise HTTPException(400, "Invalid filename.")

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    limit = max_file_size()
    if file_size is not None and file_size > limit:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Max size: {limit // 1024 // 1024}MB",
        )
    if file_size is not None and file_size <= 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    if content_type:
        normalized = content_type.split(";")[0].strip().lower()
        allowed = ALLOWED_CONTENT_TYPES[ext]
        if normalized not in allowed and normalized != "application/octet-stream":
            raise HTTPException(
                status_code=415,
                detail=f"Content type {normalized!r} does not match the file extension.",
            )


def validate_resume_bytes(content: bytes, filename: str) -> None:
    """Inspect actual bytes: signatures, archives and decompression limits."""
    limit = max_file_size()
    if not content:
        raise HTTPException(400, "Uploaded file is empty")
    if len(content) > limit:
        raise HTTPException(413, f"File too large. Max size: {limit // 1024 // 1024}MB")

    lowered = content[:8]
    if any(lowered.startswith(sig) for sig in EXECUTABLE_SIGNATURES):
        raise HTTPException(400, "This file is an executable or script, not a resume.")
    if EICAR_SIGNATURE in content:
        raise HTTPException(400, "The uploaded file failed the malware scan.")

    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        if not content.startswith(b"%PDF-"):
            raise HTTPException(400, "The uploaded file is not a valid PDF.")
        if b"%%EOF" not in content[-2048:]:
            raise HTTPException(400, "The uploaded PDF is truncated or malformed.")
    elif ext == ".docx":
        _validate_docx(content)
    elif ext == ".txt":
        if b"\x00" in content:
            raise HTTPException(400, "The uploaded text file contains binary data.")
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(400, "The text file must be UTF-8 encoded.") from exc
    else:
        raise HTTPException(400, "Unsupported file type.")


def _validate_docx(content: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_DOCX_ENTRIES:
                raise HTTPException(400, "The document archive has too many entries.")
            total_uncompressed = 0
            for info in infos:
                total_uncompressed += info.file_size
                if info.file_size > 0 and info.compress_size > 0:
                    if info.file_size / info.compress_size > MAX_COMPRESSION_RATIO:
                        raise HTTPException(400, "The document archive is suspiciously compressed.")
                if ".." in Path(info.filename).parts:
                    raise HTTPException(400, "The document archive contains an unsafe path.")
            if total_uncompressed > _settings().MAX_DOCX_UNCOMPRESSED_MB * 1024 * 1024:
                raise HTTPException(400, "The document expands beyond the allowed size.")
            names = set(archive.namelist())
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise HTTPException(400, "The uploaded file is not a valid DOCX document.")
    except zipfile.BadZipFile as exc:
        raise HTTPException(400, "The uploaded file is not a valid DOCX document.") from exc


def generate_object_name(owner_id: int | str, filename: str) -> str:
    """Random storage key. The original filename is never part of the path."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, "Invalid file type.")
    return f"resumes/{owner_id}/{uuid.uuid4().hex}{ext}"


def upload_to_minio(
    file_bytes: bytes,
    filename: str,
    interview_id: int | None,
    content_type: str | None = None,
    *,
    user_id: str | None = None,
) -> tuple[str, str]:
    """Validate and upload a private object.

    Returns (object_name, "") — the second element is always empty now. It is
    kept only so older callers that unpacked a tuple continue to work; public
    URLs are never generated for resumes.
    """
    validate_file(filename, len(file_bytes), content_type)
    validate_resume_bytes(file_bytes, filename)

    owner = user_id or interview_id or "unassigned"
    object_name = generate_object_name(owner, filename)
    if not content_type:
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"

    MinIOClient.upload_fileobj(
        file_obj=io.BytesIO(file_bytes),
        object_name=object_name,
        file_size=len(file_bytes),
        content_type=content_type,
    )
    return object_name, ""


def create_presigned_download_url(object_name: str, *, expires_seconds: int | None = None) -> str:
    settings = _settings()
    expiry = expires_seconds or settings.RESUME_PRESIGN_TTL_SECONDS
    # Presigning is purely local (HMAC of the URL); it never makes the bucket
    # public, and the link dies when it expires.
    return MinIOClient.presigned_get_url(object_name, expires_seconds=expiry)


def delete_object(object_name: str) -> None:
    MinIOClient.delete_object(object_name)


def file_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()