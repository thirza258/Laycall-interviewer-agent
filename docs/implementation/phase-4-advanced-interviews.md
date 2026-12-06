# Phase 4 — Advanced interview experiences

## Coding

- Monaco editor (locally bundled), six languages: Python, JavaScript,
  TypeScript, Java, C++ and Go.
- AI-generated challenge with visible sample tests and hidden tests. Hidden
  inputs and expected outputs are never returned by the API.
- Execution runs in a throwaway Docker container:
  no network, read-only root, writable `noexec`-off `/tmp`, dropped capabilities,
  `no-new-privileges`, non-root user, memory/CPU/PID/time limits and output caps.
  Code is transferred as a tar stream; it is never interpolated into a shell
  command and never imported by the API process.
- Submission runs hidden tests, then evaluates correctness, edge cases,
  complexity, readability, maintainability, algorithm choice and explanation.
- Disabled unless `CODING_SANDBOX_ENABLED=true`. Endpoints return 503 when the
  runtime is unavailable.

## System design

- Visual canvas with clients, gateways, load balancers, services, databases,
  caches, queues, object storage, external services, CDNs and monitoring.
- Drag nodes, connect them, edit labels/descriptions, save and reopen.
- AI review first states assumptions, then strengths, weaknesses, missing
  components, bottlenecks, failure scenarios, alternatives and improvements.
  It must name the requirement before calling a design wrong.
- Progressive follow-up questions are stored with the diagram.

## Voice

- Browser Web Speech API for speech-to-text, SpeechSynthesis for questions;
  Android uses `speech_to_text` and `flutter_tts`.
- Transcript segments are reviewed and editable before analysis.
- Pacing/filler coaching is deterministic and explicitly not an assessment of
  intelligence, competence or employability. Accents are not evaluated.
- Audio upload is opt-in, private and deletable; transcripts can be stored
  without audio.

## Candidate simulation

- AI persona generation with background, employment, projects, communication
  style, interview behaviour, strengths and weaknesses.
- Scenario types: technical screening, behavioural, senior engineering,
  internship, leadership, product/business, difficult candidate and general.
- Existing HR flow enforces 30 turns, idempotent request IDs, revision-based
  concurrency and structured interviewer feedback. Feedback creates an
  interviewer-development record for organisation analytics.

## Verification

`tests/integration/test_platform_features.py` uses a fake sandbox to test
execution/submission without Docker and a fake LLM for challenge/evaluation;
system-design analysis/follow-ups; voice transcript metrics and audio consent.
Sandbox policy is unit-reviewable in `app/domains/coding/sandbox.py`.