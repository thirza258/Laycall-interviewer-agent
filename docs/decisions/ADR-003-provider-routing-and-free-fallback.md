# ADR-003: Provider-independent router with explicit OpenRouter free policy

**Status:** Accepted

## Context

The previous client silently replaced configured non-free OpenRouter models with
`openrouter/free`. The product owner requires the shuffled free-model fallback to
remain when the OpenRouter key fails.

## Decision

Introduce `LLMRouter` and HTTP providers. Model selection follows explicit
request → admin task override → env task override → default. Two explicit
settings control free behaviour:

- `OPENROUTER_FREE_ONLY`
- `OPENROUTER_FALLBACK_TO_FREE`

The fallback shuffles the free pool and tries it after the configured model/key
fails. Explicit model choices are never silently switched to another vendor;
automatic routing may use `AI_CROSS_PROVIDER_FALLBACK`.

## Consequences

- Configured paid models are respected.
- Key/credit failures degrade to free models rather than failing the interview.
- Errors are normalised and traced; cost estimates come from the model registry.
