# Phase 1 — Foundation

## Delivered requirements

- **Authentication:** register, login, logout, refresh rotation and reuse
  detection, password reset, email verification, email change, password change,
  session listing/revocation, account deletion, optional Google OAuth.
- **Ownership:** every new interview, resume, question, answer, evaluation, HR
  session and new-domain row carries `user_id`. All access goes through
  `core/security/permissions.py`; cross-user access is a 404.
- **Private storage:** MinIO bucket policy is removed at startup and by compose
  init. Uploads validate extension, MIME, magic bytes, executable signatures,
  ZIP structure, decompression ratio/size, path traversal and malware marker.
  Downloads use short-lived presigned URLs after ownership verification.
  Resumes support upload, list, metadata, download, replace-via-upload, delete
  and association with an interview.
- **History:** dashboard, filtered/searched/sorted pagination, detail, question
  history, lifecycle transitions, deletion.
- **Database:** additive Alembic migration covering clean and existing
  databases; foreign keys, indexes, UTC timestamps, optimistic version fields.
- **Security tests:** `backend/tests/security/test_security.py` covers IDOR,
  anonymous access, expired access token, refresh reuse, password-reset reuse,
  login rate limits, oversized/executable/path-traversal uploads, ownership
  manipulation, search injection and tenant isolation.

## Verified

```bash
cd backend
python -m pytest tests/security -q
python -m pytest -q
```

Migration verification was run against PostgreSQL 16 from both an empty schema
and a schema containing legacy rows.

## Notes

- Legacy rows have `user_id = NULL` and are not exposed to ordinary users.
- Development/testing may auto-verify email addresses; production requires
  `REQUIRE_EMAIL_VERIFICATION=True` and SMTP.
- `pending` remains the stored spelling of the PREPARING state for client
  compatibility; `evaluated` is represented by a completed report and
  `evaluation_status = completed`.