# System architecture

## Runtime topology

```
React web (Vite) ─┐
Flutter Android ──┼── HTTPS ── FastAPI API ── PostgreSQL
                  │                 │
                  │                 ├── Redis (job queue, shared rate limits)
                  │                 ├── Redis worker (LLM, reports, coaching)
                  │                 ├── private MinIO (resumes, voice audio)
                  │                 └── LLM providers
                  │                        OpenRouter / OpenAI / Anthropic /
                  │                        Gemini / Ollama / compatible API
                  └── FCM (optional push)
```

The API and workers are the same Python image. The API runs migrations at
startup (`entrypoint.sh`); the worker waits for a healthy API.

## Backend layout

```
backend/app/
├── api/endpoints/        auth, users, resumes, interviews, adaptive, answers,
│                         hr_interviews, jobs, ai, coaching, performance, coding,
│                         system_design, voice, career, assessments,
│                         organizations, billing, notifications
├── core/security/        passwords, tokens, deps, permissions, rate limits,
│                         email, audit, request context
├── ai/
│   ├── providers/        provider interface + implementations
│   ├── model_registry.py model catalogue, routing, cost estimates
│   ├── prompts/          built-in definitions + DB registry
│   └── tracing/          one metadata-only trace per call
├── domains/              identity, interviews, coding, system_design, voice,
│                         coaching, performance, career, assessments,
│                         organizations, billing
├── services/             jobs, metering, notifications, existing interview pipeline
├── workers/              Redis worker loop
├── db/models/            46 tables
└── main.py               app factory, middleware, health, bootstrap
```

## Request flow

1. Request ID and security headers are attached by middleware.
2. Authentication resolves a JWT access token to a database session row. A
   revoked session or inactive user is rejected.
3. The endpoint resolves the resource through `core/security/permissions.py`.
   Cross-user lookups return **404**, never a hint that the resource exists.
4. Business work runs in a domain service. Multi-step writes use a transaction.
5. Audit entries record security-sensitive actions without private content.
6. LLM calls route through `LLMRouter`; a trace is recorded asynchronously and
   never contains prompt or response text.

## Key decisions

- **Stateless API + DB session check.** Access JWTs are short-lived; every
  request checks the session row so revocation is immediate.
- **Refresh rotation families.** Replaying a revoked refresh token revokes the
  whole family, limiting damage from a stolen token.
- **Provider router, not vendor SDKs.** Providers are implemented over HTTP so a
  new vendor does not change domain code.
- **Explicit OpenRouter policy.** Configured models are respected. Free-only and
  free-fallback behaviour are explicit settings, not implicit overrides.
- **Durable jobs.** Job state lives in PostgreSQL; Redis carries the queue.
  A worker crash can be retried because the job row is authoritative.
- **Docker sandbox boundary.** Submission code never runs inside the API
  process. The sandbox container has no network, read-only root, dropped
  capabilities, PID/CPU/memory/time limits and a writable `/tmp`.
- **Tenant isolation by membership.** Every organisation query is preceded by a
  membership lookup; organisation-owned resources always carry
  `organization_id`.

## Scaling

API, workers, audio processing and coding execution can scale independently.
Worker concurrency is not tied to API concurrency. Quotas, rate limits and job
attempt limits bound expensive work. No Kubernetes or per-domain databases were
introduced; a modular monolith with independent workers is sufficient for the
current roadmap.