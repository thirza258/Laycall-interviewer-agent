# AI infrastructure

## Provider abstraction

`app/ai/providers/base.py` defines `LLMProvider.generate`, `.stream` and
`.health_check`. Implementations:

- `OpenRouterProvider` (OpenAI-compatible + free-model policy)
- `OpenAICompatibleProvider` (OpenAI, Ollama, generic endpoints)
- `AnthropicProvider` (Messages API)
- `GeminiProvider` (generateContent / streamGenerateContent)

Capabilities (streaming, structured output, tools, context/output limits) are
declared per provider/model instead of assuming identical behaviour. Errors are
normalised into the existing `app.llm.exceptions` hierarchy; timeouts, rate
limits, empty/truncated responses and HTTP failures have distinct categories.

## Model routing

`app/ai/model_registry.py` holds the catalogue and routing metadata. A request is
resolved in this order:

1. Explicit model on the request.
2. Admin task override (`system_settings` → `ai.routing.task_models`).
3. Environment task override (`AI_TASK_MODELS`).
4. Admin default model.
5. `AI_DEFAULT_MODEL`.
6. Preference mode (`cost`, `quality`, `latency`, `balanced`) over configured
   providers, respecting `AI_PROVIDER_PRIORITY` and `disallowed_models`.

Business code sets a task (`answer_evaluation`, `question_generation`,
`career_coaching`, etc.) and never hardcodes a model.

## OpenRouter policy (bug fix)

The previous client silently replaced any non-`:free` configured model with
`openrouter/free`. The new provider respects the configured model. Two explicit
settings now govern fallback:

- `OPENROUTER_FREE_ONLY=true` — always use the shuffled free pool.
- `OPENROUTER_FALLBACK_TO_FREE=true` — if the configured model/key fails
  (auth, credits, outage, rate limit, empty/truncated output), try shuffled free
  models.

The free-model shuffle is preserved, including the requested behaviour when the
OpenRouter key fails.

## Cross-provider fallback

When a model was resolved automatically (not explicitly requested),
`AI_CROSS_PROVIDER_FALLBACK` lets the router try the default model of the next
configured provider. Explicit model choices never silently switch vendors.

## Background jobs

- Queue: Redis list `laycall:jobs`; delayed retries use a sorted set; failed
  terminal jobs go to `laycall:jobs:dead`.
- State: `jobs` table (queued, processing, completed, failed, retrying,
  cancelled, progress, attempts). The database is authoritative.
- Inline mode (`JOBS_INLINE=true`) runs handlers in the request for development
  and tests.
- Handlers are idempotent where the underlying operation allows it.
- Endpoints: `GET /api/v1/jobs/{id}`, `POST /{id}/cancel`, SSE
  `GET /{id}/events`. Errors are sanitised; payloads and stack traces are not
  exposed.

## Observability

`llm_traces` stores one metadata row per call: trace ID, request/user/interview/
job IDs, provider, model, task, prompt ID/version, input/output tokens, latency,
estimated cost, retry count, status and error category. Prompt and response text
is **not** stored. `AI_TRACE_PROMPTS` exists as a deliberate future switch but no
content column is present in this release.

Admin dashboard: `GET /api/v1/admin/ai/operations?days=7` returns requests,
failure/retry rates, average/P50/P95 latency, tokens, cost, cost per completed
interview and breakdowns by provider/model/task. An optional FCM/push and
Prometheus integration can be added without changing call sites.

Token usage is also written to `usage_events` (`llm_tokens`) for plan metering.

## Prompt registry

`prompt_templates` stores prompt ID, version, task, system instructions,
template, variables, model requirements, output schema, changelog, status,
creator and activation flag. Versions can be drafted, activated and rolled back
through `/api/v1/admin/prompts`. Built-in definitions are the safe fallback;
the database is authoritative when an active production row exists. Agents
record the prompt ID/version they used in their LLM request and traces.

## Evaluation framework

See `backend/tests/ai_evaluations/`. Datasets and tests cover structured-output
validity, evidence grounding, insufficient-evidence handling, free-model policy,
prompt activation/rollback, and provider failure normalisation. LLM-as-judge is
not the sole control: deterministic tests, schema validation and reviewed golden
fixtures are required.