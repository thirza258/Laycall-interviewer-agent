# Deployment

## Requirements

- Docker + Compose
- A PostgreSQL 16 database (compose provides one)
- Redis 7 (compose provides one)
- Private MinIO/S3 bucket (compose provides one or reuses decalove-minio)
- Outbound HTTPS to the configured LLM provider(s)
- An SMTP provider for password-reset and email-change messages
- A strong `SECRET_KEY`

## First deploy

```bash
cp .env.example .env
# Set SECRET_KEY, APP_PUBLIC_URL, ALLOWED_ORIGINS, OPENROUTER_API_KEY,
# SMTP_*, COOKIE_SECURE=True, and storage credentials.

# Self-contained stack:
docker compose -f docker-compose.full.yml up -d --build

# Or reuse decalove's MinIO:
docker compose up -d --build

curl http://localhost:8000/health/ready
```

The backend entrypoint runs `alembic upgrade head` with retries before starting
uvicorn. The worker waits for a healthy API.

## Environment notes

- `SECRET_KEY`: `openssl rand -hex 32`. Startup aborts in production if it is a
  placeholder or under 32 characters.
- `AI_CREDENTIALS_ENCRYPTION_KEYS`: one or more comma-separated Fernet keys,
  newest first. Required in production. Generate one with
  `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
  Rotate by prepending a new key and retaining the old keys until credentials
  are re-saved.
- `COOKIE_SECURE=True` is required behind HTTPS. Local HTTP compose defaults it
  to `False`; do not copy that to production.
- `ALLOWED_ORIGINS` is a JSON array of exact browser origins.
- `EMAIL_BACKEND=smtp` requires `SMTP_HOST`; `console` logs links and is for
  development only. Accounts are immediately active; email verification is not a
  requirement for any feature. SMTP is only needed for password-reset and
  email-change links.
- `OPENROUTER_FREE_ONLY=False` respects the configured model.
  `OPENROUTER_FALLBACK_TO_FREE=True` keeps the shuffled free fallback when the
  key/model fails.
- `JOBS_INLINE=False` with a running worker in production.

## Administrator access

There is no self-service admin signup. Grant the flag to an existing account:

```bash
docker compose exec backend python -m scripts.grant_admin you@example.com
# revoke with --revoke
```

## Coding sandbox (optional, high privilege)

Enable only on a dedicated host:

1. Install the Docker CLI in the backend/worker image or host.
2. Mount the Docker socket into the API/worker container, or run coding
   execution on a separate worker with the socket.
3. Set `CODING_SANDBOX_ENABLED=True`.
4. Prefer a rootless runtime or a dedicated VM; the socket grants host-level
   power. The container itself has no network, read-only root, dropped
   capabilities and resource limits, but the daemon boundary remains sensitive.

Images used: `python:3.12-slim`, `node:22-slim`, `denoland/deno:2.1.4`,
`eclipse-temurin:21-jdk`, `gcc:14`, `golang:1.23`. Pull them on the host or allow
the daemon to pull.

## Health checks

- `GET /health` — process liveness (public, used by compose and clients).
- `GET /health/live` — liveness.
- `GET /health/ready` — database, storage and Redis checks; 503 when degraded.

## Upgrades

```bash
git pull
docker compose build
docker compose up -d
```

Migrations are additive and run automatically. The platform migration was tested
upgrade/downgrade against PostgreSQL 16, including legacy rows.

## Rollback

- Application: deploy the previous image tag; the schema remains compatible with
  the previous release (additive migration).
- Schema: `alembic downgrade b7c89d1e6204` is supported by the platform
  migration. Back up first; downgrade removes the new tables and columns.
- Never reset production volumes.

## Reverse proxy

The included nginx proxies `/api/` with 300s read/send timeouts (long AI
requests) and an 11 MB request cap (10 MB resume plus multipart overhead).
Increase the timeout if you raise `QUESTION_GENERATION_TIMEOUT` above it, and
the body cap for voice audio.