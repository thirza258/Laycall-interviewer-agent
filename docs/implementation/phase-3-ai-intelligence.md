# Phase 3 — AI intelligence

## Delivered

- **Adaptive interviews:** `POST /interviews/{id}/next-question` chooses a
  planned question or an evidence-targeted follow-up. Follow-ups carry parent
  question, type, competency, rationale and difficulty. Limits: configured
  question cap, duration cap, one follow-up per parent by default, skip and end
  support. Difficulty changes store a reason in `interviews.config`.
- **Competency coverage:** `GET /interviews/{id}/coverage` aggregates assessed
  competencies (score, confidence, evidence, missing evidence) and reports target
  competencies not yet covered.
- **Evidence-based evaluation:** competency scores 1–5 with answer excerpts,
  assessment, missing evidence, recommendation and confidence. Insufficient
  evidence lowers confidence; scores without citations cannot claim high
  confidence.
- **Reports:** final review is mirrored into `interview_reports` with a
  competency profile, prompt ID/version and evaluation timestamp.
- **Career coach:** plan generation from profile, resume facts, interview
  evidence, reports and goals. Every item has objective, current/target level,
  activities, exercises, effort and measurable completion criteria. Verified
  capabilities are separated from AI suggestions.
- **Longitudinal analytics:** reports, score trend, competency radar, weakest
  competencies, confidence, improvements and evidence-backed milestones.
- **Jobs:** coaching plan and report finalisation are available as worker jobs.

## Endpoints

```
POST /api/v1/interviews/{id}/next-question
GET  /api/v1/interviews/{id}/coverage
POST /api/v1/interviews/{id}/answers/{answer_id}/competency-evaluate
GET  /api/v1/interviews/{id}/evaluations
GET  /api/v1/interviews/{id}/results
POST /api/v1/coaching/plans
GET  /api/v1/coaching/plans
PATCH /api/v1/coaching/plans/{id}/items/{item_id}
POST /api/v1/coaching/progress
GET  /api/v1/coaching/progress
GET  /api/v1/users/me/performance
```

## Verification

`tests/integration/test_platform_features.py` covers adaptive follow-ups,
unanswered-question boundaries, competency evaluation storage, coverage, report
normalisation, milestones, coaching and performance. `tests/ai_evaluations/`
covers evidence and schema validity.