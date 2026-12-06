# ADR-007: Legacy rows remain unowned and invisible

**Status:** Accepted

## Context

The pre-auth database may contain interviews, resumes and HR sessions with no
owner. Assigning them to an arbitrary account would leak data.

## Decision

Add nullable `user_id` columns, enforce ownership for all reads/writes, and leave
legacy rows unowned. Ordinary users cannot see them; an administrator can claim
or remove them deliberately.

## Consequences

- No data leak during migration.
- Legacy dashboards may appear empty until rows are claimed.
- The migration is additive and reversible.
