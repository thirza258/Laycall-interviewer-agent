# Monitoring

## Built-in

- `GET /health`, `/health/live`, `/health/ready` (DB, storage, Redis).
- `llm_traces`: provider/model/task, prompt version, tokens, latency, estimated
  cost, retry count, status, error category, user/interview/job/request IDs.
- Admin AI operations API:
  `GET /api/v1/admin/ai/operations?days=7`.
- `jobs`: progress, attempts, failure message (sanitised), completion time.
- `audit_logs`: security-sensitive events.
- Structured request errors include `request_id`; the `X-Request-ID` response
  header lets a user report a failure without exposing internals.

## Recommended stack

- **Sentry** for API/worker exceptions.
- **OpenTelemetry** for traces and metrics; export to your backend.
- **Prometheus/Grafana** for HTTP latency, error rate, queue depth, worker
  failures and provider health if you already operate it.
- **Langfuse** is optional for prompt experiments; do not duplicate the
  metadata-only trace store without a clear need.
- Provider status pages and your own synthetic checks for LLM latency.

Do not enable overlapping products without a purpose; start with Sentry +
OpenTelemetry + the admin dashboard.

## Alerts

| Signal | Threshold |
|---|---|
| `/health/ready` failing | 2 minutes |
| 5xx rate | >2% for 5 minutes |
| Auth failures/rate limits | spike vs baseline |
| Queue depth / job age | growing for 10 minutes |
| Job failure rate | >10% over 15 minutes |
| LLM failure rate | >20% over 15 minutes |
| P95 API latency | >500 ms excluding AI endpoints |
| Cost per completed interview | budget threshold |
| Storage errors | any sustained |
| Backup age | >26 hours |

## Logging rules

- Never log passwords, tokens, authorization headers, resume text, answers,
  transcripts or audio URLs.
- Keep request IDs and user/tenant IDs in operational logs; do not include
  interview content.
- Restrict log access and retention.

## Privacy of traces

Only metadata is stored. If prompt/response capture is added later, it must be
opt-in, access-controlled, redacted and time-limited (`AI_TRACE_RETENTION_DAYS`
is the intended control).