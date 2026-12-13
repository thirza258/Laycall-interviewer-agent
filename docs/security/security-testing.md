# Security testing

## Automated suite

`backend/tests/security/test_security.py` runs with the same application code as
production and asserts:

- Anonymous access to every private collection is 401.
- Expired access tokens are rejected.
- Refresh rotation produces a new token; replaying the old token is rejected and
  revokes the family.
- Refresh requests from a foreign origin are rejected.
- Password-reset tokens are single-use, revoke sessions and invalidate the old
  password.
- Login failures are rate limited.
- Weak and duplicate registrations are rejected.
- Cross-user interview, resume, HR, job and nested-resource access is 404.
- Anonymous resume download is 401.
- Deleted interviews are inaccessible.
- Search cannot widen ownership scope (parameterised queries).
- Executable-as-PDF, oversized, invalid-signature and path-traversal uploads are
  rejected.
- Organisation resources are invisible to non-members; managers cannot grant
  admin.

Additional coverage:

- `tests/unit/test_storage.py` — format/MIME/size and ZIP checks, private object
  names.
- `tests/integration/test_platform_features.py` — tenant/workspace behaviour,
  coding sandbox interface, voice consent.
- `tests/ai_evaluations/` — structured output, evidence and injection resistance.

## CI

`.github/workflows/ci.yml` runs the full backend suite, the security regressions,
the AI evaluation regressions, frontend lint/tests/build and the production
dependency audit on every push/PR. The mobile job runs formatting, analysis and
widget tests with the same Flutter version as the release workflow.

Before a public deployment:

1. `pip-audit -r backend/requirements.txt` (dependency vulnerabilities).
2. Secret scanning (gitleaks/trufflehog) on the repository and images.
3. Static analysis: `ruff`, `bandit -r backend/app`, ESLint, `flutter analyze`.
4. Container scanning (Trivy/Grype) for backend, frontend and worker images.
5. DAST against a staging deployment with an authenticated scanner.
6. Load tests for authentication, dashboard, job polling and LLM queueing.

## Manual release checklist

- [ ] No `.env`, credentials, FCM service account or signing keys committed.
- [ ] `SECRET_KEY` unique and ≥32 characters.
- [ ] HTTPS and `COOKIE_SECURE=True`.
- [ ] `ALLOWED_ORIGINS` explicit.
- [ ] SMTP configured; verification required.
- [ ] MinIO bucket has no anonymous policy.
- [ ] Coding sandbox disabled unless reviewed; Docker socket restricted.
- [ ] Backups tested; restore documented.
- [ ] Logs do not contain tokens, passwords, resume text or answers.
- [ ] Dependency and container scans clean or triaged.