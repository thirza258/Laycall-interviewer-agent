# ADR-001: Keep a modular monolith with independently scalable workers

**Status:** Accepted

## Context

The existing backend is a small FastAPI application. The PRD adds authentication,
storage, AI routing, jobs, coaching, coding, organisations and billing.

## Decision

Keep one FastAPI deployment and organise code by domain. Add a separate worker
process from the same image for long-running AI/analysis jobs. Do not introduce
Kubernetes, per-domain databases or microservices.

## Consequences

- Simple deployment and transactions.
- Workers scale independently of HTTP traffic.
- Domain boundaries are enforced by module structure and services, not network
  calls. A future split is possible because domains do not share ORM internals.
