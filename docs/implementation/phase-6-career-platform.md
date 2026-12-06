# Phase 6 — Career platform

## Delivered

### Career roadmaps

`POST/GET /api/v1/career/roadmaps`, milestone completion with evidence,
revision (creates a new roadmap and marks the previous one `superseded`), and
generation from profile, resumes, reports and competency evidence.

### Skill assessments

Reviewed question bank (`assessment_question_bank`) seeded with backend,
frontend, data and general competencies. Assessments select matching role and
seniority questions, fall back to general questions, hide correct answers, score
multiple choice deterministically, use the LLM only for short answers/scenarios,
and return competency scores, weak areas, confidence and next steps. The response
states that this is not a certified qualification.

### HR workspace

Organisation-scoped interview templates, question library, competency
frameworks, and interviewer-development metrics (question quality, follow-up,
coverage, fairness) computed from completed HR practice sessions. Managers can
create resources; all members can read.

### Organisations and tenant isolation

- Five roles: owner, admin, hr_manager, interviewer, member.
- Invitations are emailed, hashed, single-use, expiring and tied to the invited
  address.
- Every organisation lookup is membership-checked; non-members receive 404.
- Every organisation-owned resource carries `organization_id`; cross-organisation
  access is tested.
- The platform admin override is synthetic and never persists or appears in
  member lists.

### Analytics

Individual analytics (progress, readiness, goals) live in Phase 3 performance.
Organisation analytics are aggregated: members, practice sessions, completions,
evaluations and training participants. Resumes, transcripts and answers are
never included. Manager-only access is enforced.

### Plans, entitlements and metering

- Catalog: free, pro, team, business with configurable features and quotas.
- Server-side enforcement of feature availability, interview quota, voice
  minutes, coding executions, coaching plans, assessments and storage.
- Graceful quota errors explain the limit and reset period.
- Usage events track interviews, LLM tokens/cost, coding executions, voice
  minutes, coaching plans and assessments.
- **No payment integration.** Subscription changes are administrator actions;
  the plan model is designed to accept a future verified webhook. Client redirects
  are not trusted.

## Endpoints

```
/career/roadmaps...
/assessments...
/organizations...
/organizations/{id}/hr/templates|questions|frameworks|interviewers
/organizations/{id}/analytics
/plans, /subscriptions/me, /usage
/admin/subscriptions/{user_id}/assign
```

## Verification

`tests/integration/test_platform_features.py` covers assessments, plans/usage,
organisation workspace and analytics. `tests/security/test_security.py` covers
cross-organisation access and role boundaries.