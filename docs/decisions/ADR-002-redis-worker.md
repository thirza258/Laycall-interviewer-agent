# ADR-002: Purpose-built Redis worker instead of Celery/ARQ

**Status:** Accepted

## Context

The PRD requires Redis, durable job state, retries, cancellation, progress and a
worker process. The repository had no queue implementation.

## Decision

Use Redis lists/sorted sets for transport and the `jobs` table for authoritative
state. A small worker loop (`python -m app.workers.worker`) runs registered
handlers. Inline execution is supported for development and tests.

## Consequences

- No additional framework dependency or duplicate abstractions.
- Jobs survive worker restarts and can be retried from the database.
- Delayed retries and dead-letter handling are explicit.
- Scheduling/cron and complex workflows are not provided; add them deliberately
  if needed.
