# Laycall Interviewer

Laycall is an AI interview and career-development platform. It helps candidates
practise realistic interviews, gives evidence-grounded feedback, coaches skill
gaps, and lets interviewers rehearse against consistent fictional candidates.

- **Candidate practice:** resume upload, tailored questions, adaptive follow-ups,
  evidence-based evaluations and reports.
- **Interviewer practice:** AI candidates with backgrounds, personalities and
  structured interviewer feedback.
- **Career platform:** coaching plans, performance history, coding and system
  design practice, voice practice, career roadmaps, skill assessments, HR
  workspaces and organisations.
- **Web + Android:** the React app and Flutter client share the same account, API
  and data.

The product has no paid plans or usage quotas. Every account can use every
feature. Users may optionally add their own OpenRouter API key in Settings; it is
encrypted at rest and used only for that account's AI requests. The server-wide
free-model configuration remains a fallback when available.

## Repository

```
backend/    FastAPI, SQLAlchemy async, Alembic, Redis worker, tests
frontend/   React 19 + Vite 8 + Tailwind 4
mobile/     Flutter Android client
docs/       PRD, architecture, security, operations, ADRs, phase reports
```

The landing page is static at `/`; the React application is served at `/app/`.

## Quick start (Docker, self-contained)

```bash
cp .env.example .env
openssl rand -hex 32          # put this in SECRET_KEY
# Set OPENROUTER_API_KEY, APP_PUBLIC_URL, ALLOWED_ORIGINS, SMTP_* as needed.

docker compose -f docker-compose.full.yml up -d --build
curl http://localhost:8000/health/ready
```

Open `http://localhost:3000/app/`.

Registration has no email-verification gate: accounts are usable immediately.
SMTP is only needed for password-reset and email-change links. Users can add
their own OpenRouter key at **Settings → OpenRouter API key**; the key is
encrypted at rest and never returned by an API.

The default `docker-compose.yml` reuses the MinIO server from the decalove
deployment (network `decalove_default`); use the full compose file when that
stack is unavailable. Both create a **private** bucket and start PostgreSQL,
Redis, the API, a worker and the web client.

### Local development

```bash
# Backend
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn main:app --reload

# Frontend
cd frontend
npm install
npm run dev

# Worker (optional; JOBS_INLINE=true runs jobs in-process)
cd backend
python -m app.workers.worker
```

## Authentication

- Email/password with Argon2id and a 10-character, two-class policy.
- Short-lived JWT access tokens; rotating opaque refresh tokens stored hashed.
- Access tokens live in memory in the browser; refresh uses an HttpOnly,
  SameSite=Strict cookie. Android stores tokens in the Android Keystore.
- Reusing a revoked refresh token revokes the whole rotation family.
- Password reset, email change, session revocation and account deletion are
  implemented. Email verification is not required.
- Google OAuth is optional (`GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`).
- Production refuses to start with a placeholder `SECRET_KEY`.

Every interview, resume, HR session, job, coaching plan, roadmap, assessment and
organisation resource is ownership-checked server-side. Cross-user access
returns 404.

## AI providers

OpenRouter is the default. OpenAI, Anthropic, Gemini, Ollama and any
OpenAI-compatible endpoint can be configured. Each request is routed by task
(question generation, evaluation, reporting, coaching, etc.).

The OpenRouter client respects the configured model. The shuffled free-model
fallback remains available when the key or model fails:

```env
OPENROUTER_MODEL=nvidia/nemotron-3-ultra-550b-a55b:free
OPENROUTER_FREE_ONLY=False
OPENROUTER_FALLBACK_TO_FREE=True
```

AI calls record metadata-only traces (provider, model, prompt version, tokens,
latency, cost, status). Prompt/answer text and user credentials are not stored in
traces. Admins can inspect operations at `/api/v1/admin/ai/operations` and manage
prompt versions at `/api/v1/admin/prompts`.

### Per-user OpenRouter keys

`PUT /api/v1/ai/openrouter-key` stores an optional user key encrypted with a
dedicated `AI_CREDENTIALS_ENCRYPTION_KEYS` Fernet key ring (required in
production). `GET` returns only a masked status and `DELETE` removes it. Request
and background-job contexts load the decrypted key for that account's OpenRouter
calls, without exposing it to the browser after submission.

To rotate the encryption ring, generate a new Fernet key and place it first in
the comma-separated `AI_CREDENTIALS_ENCRYPTION_KEYS` value, keeping the old keys
after it. All listed keys decrypt; only the first encrypts new submissions.

## Tests

```bash
cd backend
python -m pytest -q                 # 384+ tests
python -m pytest tests/security -q
python -m pytest tests/ai_evaluations -q

cd frontend
npm test -- --run
npm run build

cd mobile
flutter test                        # requires the Flutter SDK
```

The backend suite uses SQLite and stubs LLM/storage boundaries; migrations were
separately verified against PostgreSQL 16 from clean and legacy schemas.

## Database

`alembic upgrade head` adds the platform schema. The migration is additive and
downgrade-capable. Key tables are documented in
[`docs/architecture/database-design.md`](docs/architecture/database-design.md).

## Security highlights

- Private MinIO bucket; anonymous downloads removed.
- Upload validation: extension, MIME, magic bytes, executables, ZIP bombs,
  malware marker, size and path traversal.
- Short-lived presigned resume downloads after ownership checks.
- Uniform ownership errors; audit trail with sanitised metadata.
- Rate-limited login/registration/reset; optional Redis-backed shared limits.
- Coding submissions execute only in a locked-down Docker container and only when
  explicitly enabled.
- Security headers, explicit CORS origins and request IDs.

See [`docs/security/threat-model.md`](docs/security/threat-model.md) and
[`docs/security/security-testing.md`](docs/security/security-testing.md).

## Documentation

- [PRD](docs/PRD.md)
- [System architecture](docs/architecture/system-architecture.md)
- [Authentication design](docs/architecture/authentication-design.md)
- [AI infrastructure](docs/architecture/ai-infrastructure.md)
- [Phase reports](docs/implementation/)
- [Deployment](docs/operations/deployment.md)
- [Backup and recovery](docs/operations/backup-recovery.md)
- [Monitoring](docs/operations/monitoring.md)
- [Architecture decisions](docs/decisions/)

## Notes and limitations

- The existing Flutter client is extended instead of a Kotlin rewrite (ADR-004).
- FCM push is implemented server-side but the Android build needs a Firebase
  configuration; in-app notifications work today.
- The coding sandbox is disabled by default and requires Docker socket access.
- Legacy rows created before ownership are unowned and invisible to users.
- This project is under nevatal.id for educational purposes.