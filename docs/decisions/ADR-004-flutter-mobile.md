# ADR-004: Extend the existing Flutter client rather than rewriting in Kotlin

**Status:** Accepted

## Context

The PRD proposes a Kotlin/Jetpack Compose client. The repository already ships a
working Flutter Android application, tests, and a GitHub Actions release
pipeline. The engineering rules require preserving working functionality and
avoiding duplicate architecture.

## Decision

Extend the Flutter client with authenticated API access, secure token storage and
history sync. Do not create a second Android client.

## Consequences

- Existing interview, HR, voice, course and offline features continue to work.
- Secure storage uses Android Keystore via `flutter_secure_storage`.
- The PRD's Kotlin-specific module layout is not reproduced. The shared backend
  contract and feature parity are what matter.
- Push remains backend-ready but requires a Firebase configuration in the app.
