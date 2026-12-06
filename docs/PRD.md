# Laycall Interviewer — Product Requirements Document

**Status:** Implemented (Phases 1–6, payment-provider integration excluded by request)
**Repository:** `thirza258/Laycall-interviewer-agent`
**Platforms:** React web app, Flutter Android app, FastAPI backend, Redis workers

## 1. Product vision

Laycall helps people prepare for real professional interviews. It supports two
complementary modes:

1. **Candidate practice** — the user answers AI-generated questions and receives
   evidence-grounded feedback.
2. **Interviewer practice** — the user interviews a fictional AI candidate with a
   consistent professional background.

The platform extends this into a continuous development loop: professional
profile → skills assessment → role and gap analysis → realistic practice →
evidence-based feedback → personalised learning → measured improvement.

## 2. Implemented scope

| Phase | Delivered |
|---|---|
| 1. Foundation | Email/password auth, Argon2id, rotating refresh sessions with reuse detection, password reset, email verification, optional Google OAuth, ownership checks on every resource, private MinIO with presigned downloads, resume lifecycle, persistent interview history and dashboard, audit log, security regression suite |
| 2. AI infrastructure | Provider interface for OpenRouter/OpenAI/Anthropic/Gemini/Ollama/OpenAI-compatible endpoints, model registry, task routing, explicit free-model fallback policy, Redis worker queue with DB-backed jobs, LLM traces with token/cost/latency metrics, versioned prompt registry, AI regression-test framework |
| 3. AI intelligence | Adaptive follow-up questions, difficulty reasons, competency coverage, evidence-based competency evaluations with confidence and missing evidence, AI career coach and learning plans, longitudinal performance analytics and milestones |
| 4. Advanced experiences | Monaco coding editor with isolated Docker execution, system-design canvas with AI review and progressive questions, voice practice using device speech recognition and TTS with consent-controlled audio, fictional candidate simulation with interviewer evaluation |
| 5. Mobile | Flutter Android client retained and extended: Keystore-backed tokens, login/registration, automatic refresh, authenticated API client, history sync, existing offline learning and voice support |
| 6. Career platform | Career roadmaps, reviewed skill-assessment bank, HR workspace (templates, question library, competency frameworks, interviewer development), organizations with five roles and tenant isolation, individual/organisation analytics, plans, entitlements, quotas and usage metering |

Payment processing is deliberately **not** integrated. Plans, quotas and
entitlements are enforced server-side; plan assignment is currently an
administrator action and is designed to accept a future verified billing webhook.

## 3. Product principles

- **Evidence over impressions.** Every competency score carries answer excerpts,
  confidence and missing-evidence notes.
- **Provider independence.** Business logic never imports a vendor SDK directly.
- **Privacy by design.** Resumes, transcripts and recordings are private; storage
  downloads are short-lived signed URLs; analytics are aggregated.
- **Cross-platform continuity.** Web and Android share the same account, API and
  data model.
- **Measurable progress.** Performance is compared across interviews, and
  milestones are only awarded from recorded data.
- **No mock features.** Every endpoint persists real data and every AI surface
  calls the configured provider abstraction.

## 4. Non-goals / known limitations

- No payment provider, invoices or checkout. See ADR-005.
- The existing Flutter Android client is extended instead of replacing it with a
  Kotlin rewrite. See ADR-004.
- FCM credentials are supported by the backend, but the Flutter build does not
  yet ship a Firebase configuration; in-app notifications and preferences work.
- Offline **learning** works (bundled catalogue + local progress). Offline queueing
  of server interview answers is intentionally not offered because the server is
  authoritative and answers are not idempotent.
- The coding sandbox is disabled unless an operator explicitly enables Docker
  access. It never executes user code in the API process.
- Legacy rows created before ownership was introduced have `user_id = NULL` and
  are invisible to ordinary users; they can be claimed by an administrator if
  needed.

## 5. Success metrics

Activation (first interview), engagement (interviews per active user), retention
(7/30 days), competency improvement, evidence-grounding rate, provider failure
rate, job success rate, API latency, AI cost per completed interview, mobile MAU,
roadmap completion, assessment participation and organisation training activity.

## 6. Detailed requirements

The full phase requirements supplied for this project remain the source of
truth for behaviour. Implementation notes, contracts and deviations are recorded
in `docs/implementation/`, architecture decisions in `docs/decisions/`, and the
security posture in `docs/security/`.