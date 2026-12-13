# Phase 5 — Mobile

## Decision

The repository already contained a Flutter Android client with a release
workflow. The client is extended rather than replaced by a new Kotlin app.
See ADR-004. It uses the same FastAPI service; no mobile-only business logic.

## Delivered

- Keystore-backed access/refresh token storage (`flutter_secure_storage`).
  Tokens are never written to SharedPreferences or bundled into the APK.
- Login and registration screens with validation, error states and password
  guidance.
- API client:
  - Bearer access token on every request;
  - transparent refresh-and-retry on 401;
  - `X-Client: native` so refresh tokens are returned for secure storage;
  - rotation persistence; failed refresh clears the session;
  - typed errors, timeouts and safe GET retries (existing behaviour);
  - authenticated multipart resume uploads with refresh retry.
- Auth gate in the app shell. The existing mock-interview, HR practice, voice
  input/TTS, courses, question bank, drafts and local recovery continue to work.
- History sync from the server into the local cache; server remains
  authoritative.
- Existing offline learning catalogue and local progress remain available.
- Settings shows the signed-in account, verification warning and sign-out.

## Limitations

- The Flutter build does not include a Firebase configuration. The backend
  supports FCM (device tokens, data-minimised push), but the Android app
  currently uses in-app notifications rather than FCM delivery. Add
  `google-services.json` and the Firebase plugin to enable push without changing
  the API.
- No offline queue for interview answers: submissions are not idempotent and the
  server is authoritative. Learning progress is local and does not sync.
- Flutter is not installed in the development environment used for this change,
  so `flutter test` was not executed here. The release workflow remains the
  build gate.

## Verification

The existing widget test was updated to provide an authenticated controller.
CI runs `flutter pub get`, `flutter analyze`, `flutter test` and release builds.