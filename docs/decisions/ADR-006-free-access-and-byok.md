# ADR-006: Free access and user-provided OpenRouter keys

**Status:** Accepted (2026-12-06)

## Context

The previous platform shipped four usage tiers even though no payment provider
was integrated. The product uses OpenRouter's free models, and users asked to be
able to supply their own OpenRouter key instead of being limited by plans. Email
verification created an unnecessary signup barrier.

## Decision

- Remove paid plans, plan pages, subscription/usage routes and all feature/quota
  enforcement. Every account has every feature.
- Accounts are active immediately. Email remains the login and recovery address,
  but email verification is not required.
- Allow each account to save an optional OpenRouter API key. Encrypt it at rest
  with a Fernet key derived from `SECRET_KEY`; never return or log the plaintext.
- Apply the user key to that account's AI calls, including background jobs. Fall
  back to the server-wide free OpenRouter configuration when no user key exists.
- Adopt neutral charcoal surfaces in dark mode and white surfaces in light mode,
  replacing the previous navy/indigo chrome.

## Consequences

- Legacy plan and subscription tables are dropped by migration `f3c8a1d6b742`.
  Only `usage_events` remains for AI cost accounting.
- Provider keys are encrypted with a dedicated `AI_CREDENTIALS_ENCRYPTION_KEYS`
  ring (required in production). New keys are added first; previous keys remain
  as decrypt-only entries until old credentials are re-saved. Rotation of the
  application `SECRET_KEY` no longer affects stored provider keys.
- Removing verification means SMTP is only required for password-reset and
  email-change messages.
- Abuse control now relies on login/AI rate limits, job limits and provider-side
  OpenRouter limits rather than product quotas.
