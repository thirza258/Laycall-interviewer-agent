# Threat model

## Assets

- Password hashes, refresh/reset tokens, OAuth links.
- Resumes and extracted text.
- Interview questions, answers, transcripts and reports.
- Interviewer practice sessions and organisation membership data.
- LLM provider keys, application secret, storage credentials.
- Plan entitlements and usage records.

## Trust boundaries

1. Browser/mobile client → API (untrusted input, authenticated sessions).
2. API → PostgreSQL/Redis/MinIO (trusted services, least-privilege credentials).
3. API → LLM providers (data leaves the deployment; prompts contain interview
   context).
4. API → Docker daemon (high privilege; coding sandbox).
5. Organisation member → organisation resources (tenant boundary).

## Principal threats and mitigations

| Threat | Mitigation |
|---|---|
| Credential stuffing / brute force | Argon2id, per-IP/email rate limits, generic login errors, audit |
| Stolen refresh token | Rotation, family revocation on reuse, hash-only storage, short access TTL |
| Access token theft | 15-minute TTL, session-row check, logout revocation |
| IDOR / UUID guessing | Ownership checks on every lookup; 404 on cross-user access |
| Tenant escape | Membership check per request, `organization_id` on every owned row, isolation tests |
| Resume download leak | Private bucket, anonymous policy removed, short-lived presigned URLs after ownership |
| Malicious upload | Extension/MIME/magic checks, executable signatures, EICAR, ZIP bomb/path checks, size cap |
| XSS | JSON API + React escaping; no `dangerouslySetInnerHTML`; CSP-friendly headers |
| SQL injection | SQLAlchemy parameter binding; no string-built SQL |
| CSRF | Bearer access token for mutations; refresh cookie SameSite=Strict + Origin check |
| Prompt injection | Instructions state data is not authoritative; structured JSON validation; no tool execution from user content |
| LLM key compromise | Keys only in backend env; never in mobile/web bundles |
| Arbitrary code execution | Docker sandbox, no network, read-only root, capability drop, resource limits; disabled by default |
| Denial of service via AI | Queueing, bounded retries, per-user quotas, rate limits, timeouts |
| Sensitive observability | Traces store metadata only; audit metadata sanitised; no prompt/answer content |
| Insider/admin abuse | Admin endpoints audited; organisation analytics aggregated; no private transcript exposure |

## Residual risks

- The coding sandbox requires access to the Docker socket if enabled. Prefer a
  dedicated sandbox host or rootless runtime; see deployment docs.
- LLM providers receive interview context; a data-processing agreement is an
  operational requirement.
- Console email backend prints verification links in logs; use SMTP in
  production and restrict log access.
- Push notification credentials, if enabled, are high-value secrets.
- No penetration test or external audit has been performed.

## Privacy

- Resumes, transcripts and recordings are private.
- Analytics are aggregated; organisation roles can see individual interviewer
  metrics only through manager-only endpoints, never transcripts.
- Account export and deletion are implemented.
- Retention of LLM traces is configurable; prompt/response capture is not
  enabled.
- Indonesian UU PDP obligations should be reviewed before commercial or
  organisation launch.