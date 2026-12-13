# Laycall authentication

## Overview

Laycall uses first-party email/password authentication with optional Google
OAuth. All interview, resume, coaching and organisation data is scoped to the
authenticated owner. Accounts are immediately usable; there is no email
verification gate.

- **Resource identifier:** `https://interview.nevatal.id`
- **API base:** `/api/v1`
- **Authentication:** Bearer access token (`Authorization: Bearer <jwt>`)
- **Refresh:** rotating opaque token, HttpOnly cookie for browsers or request
  body for native clients (`X-Client: native`)

## Browser flow

1. `POST /api/v1/auth/register` or `POST /api/v1/auth/login` with JSON
   `{email, password}` (registration also needs `display_name`). The response
   contains a short-lived `access_token` and sets the refresh cookie.
2. Keep the access token in memory and send it as a Bearer header.
3. On `401`, `POST /api/v1/auth/refresh`. The cookie is rotated and a new access
   token is returned.
4. `POST /api/v1/auth/logout` revokes the refresh session and clears the cookie.

Access tokens expire after 15 minutes by default. Refresh tokens expire after 30
days and rotate on every use. Replaying a revoked token revokes the whole
rotation family.

## Native flow

Send `X-Client: native` on register/login/refresh. The JSON response also
contains `refresh_token`; store it in Android Keystore / iOS Keychain and send it
in the refresh body:

```json
{ "refresh_token": "..." }
```

Never store long-lived credentials in plain preferences or local storage.

## Account endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/auth/register` | Create account |
| POST | `/api/v1/auth/login` | Sign in |
| POST | `/api/v1/auth/refresh` | Rotate refresh token |
| POST | `/api/v1/auth/logout` | Revoke session |
| POST | `/api/v1/auth/password-reset/request` | Request reset link |
| POST | `/api/v1/auth/password-reset/confirm` | Set new password |
| POST | `/api/v1/auth/change-email` | Request email change |
| GET | `/api/v1/users/me` | Current profile |
| GET | `/api/v1/users/me/sessions` | Active sessions |
| DELETE | `/api/v1/users/me/sessions/{id}` | Revoke one session |
| DELETE | `/api/v1/users/me` | Delete account |

## Errors

Errors use a structured body while keeping `detail` for compatibility:

```json
{
  "error": {
    "code": "RESOURCE_ACCESS_DENIED",
    "message": "You do not have permission to access this resource.",
    "request_id": "…"
  },
  "detail": "You do not have permission to access this resource."
}
```

Cross-user resource access returns `404`, not `403`, so identifiers cannot be
enumerated.

## Security

- Argon2id password hashing; strong password policy.
- Login/registration/reset rate limits.
- Single-use hashed password-reset and email-change tokens.
- Accounts are immediately usable; no email-verification gate.
- CSRF protection: Bearer tokens for mutations, SameSite=Strict refresh cookie,
  Origin allow-list on refresh.
- Optional Google OAuth with signed state and single-use exchange code.
- Session revocation invalidates access tokens because each request checks the
  session row.

## Discovery endpoints

- OpenAPI: `/api/openapi.json`
- Swagger UI: `/api/docs`
- Health: `/health`

There is no anonymous agent-registration or token-provisioning endpoint.
Automated clients must authenticate as a user.