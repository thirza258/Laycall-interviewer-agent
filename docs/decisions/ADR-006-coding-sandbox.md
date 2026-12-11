# ADR-006: Docker-isolated coding execution, disabled by default

**Status:** Accepted

## Context

Coding interviews require executing untrusted submissions. Running them in the
FastAPI process would be unacceptable.

## Decision

Execute each submission in a throwaway Docker container with no network,
read-only root, a writable `/tmp`, a non-root user, dropped capabilities,
`no-new-privileges`, PID/CPU/memory limits and a hard timeout. The source and
test input are streamed as a tar archive; code is never interpolated into a shell
command. The feature is disabled unless `CODING_SANDBOX_ENABLED=true`.

## Consequences

- The API process never imports or evaluates user code.
- The Docker daemon is a high-privilege dependency; use a dedicated host or
  rootless runtime.
- Image pulls and execution add latency; tests use a fake sandbox.
