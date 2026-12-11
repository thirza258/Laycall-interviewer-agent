# Database design

Migrations: `backend/alembic/versions/`. The platform migration is
`c1a2b3d4e5f6_platform_foundation.py` and is additive.

## Identity

| Table | Purpose |
|---|---|
| `users` | Account, role flags |
| `user_profiles` | Professional profile, notification preferences, AI preferences, encrypted optional OpenRouter key |
| `user_sessions` | Hashed rotating refresh tokens, family ID, revocation |
| `one_time_tokens` | Hashed single-use password-reset/email-change/OAuth-exchange tokens |
| `oauth_accounts` | External identity links |
| `audit_logs` | Security-sensitive activity; no private content |
| `device_tokens` | FCM registrations |

## Interviews and evidence

| Table | Purpose |
|---|---|
| `interviews` | Candidate/coding/design sessions, config, lifecycle, owner |
| `job_descriptions` | Raw job description |
| `resumes` | Private object key, extracted text, owner, optional interview |
| `questions` | Planned questions and adaptive follow-ups |
| `answers` | Latest and historical answers, text/voice source |
| `evaluations` | Legacy per-answer scores plus evidence/confidence |
| `competency_evaluations` | Evidence-grounded competency scores (1–5) |
| `interview_reports` | Normalised final report and competency profile |
| `interview_specs` | Existing pipeline JSON (JD/resume/gap/spec/questions/assessment) |
| `hr_interviews` | HR practice sessions, persona, scenario, organisation |

## AI infrastructure

| Table | Purpose |
|---|---|
| `llm_traces` | Provider, model, task, prompt version, tokens, latency, cost, status |
| `prompt_templates` | Versioned prompts, status, activation |
| `system_settings` | Admin-editable routing JSON |
| `jobs` | Durable job state, attempts, progress, idempotency key |

## Advanced experiences

`coding_sessions`, `coding_submissions`, `system_design_sessions`,
`voice_sessions` (transcript, optional private audio, consent, metrics).

## Career and organisations

`coaching_plans`, `coaching_plan_items`, `coaching_progress`,
`performance_milestones`, `career_roadmaps`, `roadmap_milestones`,
`skill_assessments`, `assessment_questions`, `assessment_responses`,
`assessment_question_bank`.

`organizations`, `organization_members`, `organization_invitations`,
`interview_templates`, `question_library`, `competency_frameworks`,
`interviewer_evaluations`.

## Operational accounting

`usage_events` remains for AI token/cost accounting. The former
`subscription_plans` and `subscriptions` tables were dropped in migration
`f3c8a1d6b742`; no plan data is read or enforced.

## Data rules

- UUID strings for user-facing identifiers (SQLite-compatible).
- Integer IDs retained for existing interview-domain rows.
- Foreign keys use explicit `CASCADE`, `SET NULL` or `RESTRICT`.
- UTC timestamps, `created_at`/`updated_at` on mutable entities.
- Optimistic concurrency: `interviews.version`, `hr_interviews.revision`.
- Ownership columns on interviews, resumes, questions, answers, evaluations and
  every new user-owned table. Legacy rows may have `user_id = NULL`.
- Indexes on owner columns, statuses, timestamps, trace dimensions and
  frequently filtered search fields.

## Deletion policy

- Deleting an interview cascades to its questions, answers, evaluations, spec,
  report and competency evaluations. Resumes are `SET NULL` in the model
  (existing installations keep the historical cascade behaviour).
- Deleting a resume removes the storage object only when no other row references
  the same object key.
- Account deletion removes the user, cascades personal rows, explicitly deletes
  usage events and AI traces, and removes private storage objects best-effort.