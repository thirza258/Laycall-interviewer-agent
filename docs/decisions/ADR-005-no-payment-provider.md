# ADR-005: Implement plans/entitlements/metering without a payment provider

**Status:** Accepted (explicit user instruction)

## Context

Phase 6 includes billing. The user explicitly excluded any payment
implementation. Entitlements still need to be enforceable and auditable.

## Decision

Implement configurable plans, subscriptions, entitlements, quotas and usage
events. Do not implement checkout, invoices, cards or webhook verification.
Administrators assign plans. Subscription status is never trusted from a client
redirect.

## Consequences

- All quota/entitlement logic is ready for a future provider.
- A future integration must add signature-verified, idempotent webhooks and keep
  payment state separate from entitlement state.
- No revenue can be collected in this build.
