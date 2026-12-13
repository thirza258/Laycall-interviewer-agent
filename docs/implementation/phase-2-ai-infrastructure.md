# Phase 2 — AI infrastructure

## Delivered

- Provider abstraction with OpenRouter, OpenAI, Anthropic, Gemini, Ollama and
  generic OpenAI-compatible implementations. Streaming, structured output,
  timeouts, retries, rate-limit handling, token extraction, health checks and
  normalised errors.
- Model registry and task routing. Request → admin task override → env task
  override → admin default → env default → preference-mode selection.
- OpenRouter bug fix: configured models are respected. `OPENROUTER_FREE_ONLY`
  and `OPENROUTER_FALLBACK_TO_FREE` are explicit policies; free models are
  shuffled and used when the key/model fails.
- Redis queue + durable `jobs` table, retries, dead-letter list, cancellation,
  progress, idempotency keys, worker process, polling and SSE status.
- Prompt registry with versions, activation, rollback, output schema and
  changelog. Agents record prompt ID/version in traces.
- Metadata-only LLM tracing and admin operations dashboard (latency percentiles,
  failure/retry rates, tokens, cost, cost per report, breakdowns).
- Regression framework in `backend/tests/ai_evaluations/`.

## Verification

```bash
python -m pytest tests/unit/test_llm_client.py -q
python -m pytest tests/integration/test_platform_features.py -q
python -m pytest tests/ai_evaluations -q
```

## Notes

- The queue is a small purpose-built Redis worker rather than Celery/ARQ, so the
  repository has one queue implementation. ADR-002.
- `JOBS_INLINE=true` is the development/test path; production compose runs the
  worker and sets inline mode off.
- Prompt content is never persisted in traces.