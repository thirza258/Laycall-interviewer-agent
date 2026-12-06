# Authentication and authorization design

## Credentials

- Passwords: Argon2id (`argon2-cffi`), 64 MiB memory, 2 iterations, 2 lanes.
- Policy: at least 10 characters, two character classes, not the email/name,
  common-password rejection, 128-character maximum.
- No password is ever logged. OAuth-only users may have no password hash.

## Tokens

| Token | Form | Storage | Lifetime |
|---|---|---|---|
| Access | HS256 JWT (`sub`, `sid`, `adm`, `typ=access`) | Client memory / Bearer header | 15 minutes |
| Refresh | Opaque 48-byte random string | SHA-256 hash in `user_sessions`; raw in HttpOnly cookie (web) or Keystore (Android) | 30 days |
| Reset / verification | Opaque random | SHA-256 hash in `one_time_tokens` | 30 min / 24 h |

Refresh rotation:
1. The presented token hash is looked up.
2. A revoked token is **reuse**: every non-revoked session in its family is
   revoked immediately.
3. A valid token is revoked and a new token is issued in the same family.
4. The access token is bound to the specific session row; revoking the session
   invalidates all access tokens for it.

Browser refresh uses `HttpOnly`, `SameSite=Strict`, `Secure` (unless explicitly
disabled for local HTTP) and path `/api/v1/auth`. Refresh requests carrying a
foreign `Origin` are rejected. Native clients send `X-Client: native` and receive
the refresh token in the response body for Keystore storage.

## Registration and recovery

- Email ownership is verified before sensitive operations when
  `REQUIRE_EMAIL_VERIFICATION` is effective. Development/testing may auto-verify.
- Password-reset tokens are single-use, expire quickly and revoke all sessions
  when used. The request endpoint always returns a generic response.
- Email changes require the current password and verification of the new
  address.
- Password changes revoke all sessions and send a security notice.

## OAuth

Google OAuth is optional. State is a signed, expiring JWT. The callback exchanges
the code server-side, requires a verified Google email, links by provider
account ID or verified email, and redirects with a single-use exchange code —
never an access token in the URL. Disconnecting the only sign-in method is
blocked until a password exists.

## Authorization

`app/core/security/permissions.py` is the single place for resource checks.

- Every endpoint that touches an interview, resume, HR session, job, coding
  session, design session, voice session, plan, roadmap or assessment resolves
  the row and compares `user_id`.
- Cross-user access returns **404**, so identifiers cannot be probed.
- Admin access is explicit and audited.
- Organisation access requires an active membership. Role checks use a minimum
  rank (`member < interviewer < hr_manager < admin < owner`). A platform admin
  gets a synthetic, non-persisted owner membership for support operations.
- Organisation resources are always filtered by `organization_id`; a membership
  in one organisation grants nothing in another.
- Questions, answers, evaluations and reports are reached through their
  interview and are covered by the interview ownership check.
- Job, notification, device-token and session lookups are owner-scoped.

## Rate limits

Per-IP login/registration/reset limits are enforced in memory, or in Redis when
`REDIS_URL` is configured. Login failures count against the account and IP;
successful login resets the counters. Redis failure degrades to the in-process
limiter rather than failing open.

## Audit and privacy

`audit_logs` records register/login success/failure, refresh/reuse, logout,
password reset/change, session revocation, resource deletion, organisation and
subscription changes, and denied cross-user access. Metadata is sanitised;
passwords, tokens, answers and resume text are never written.

## Production requirements

- `SECRET_KEY` must be unique and at least 32 characters; placeholder values
  abort startup.
- `ALLOWED_ORIGINS` must be explicit.
- Use HTTPS and `COOKIE_SECURE=True`.
- Configure SMTP before enabling verification in production.