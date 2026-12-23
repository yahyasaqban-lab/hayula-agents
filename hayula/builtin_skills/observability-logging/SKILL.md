---
name: observability-logging
description: Add structured JSON logging, OpenTelemetry tracing, and health/metrics endpoints.
---

# Observability & Logging

1. **Structured Logs:** Emit JSON logs with `timestamp`, `level`, `request_id`/`trace_id`, and `duration_ms`—never log secrets.
2. **Health Endpoints:** Expose `/healthz` (liveness) and `/readyz` (dependency readiness).
3. **Metrics & Traces:** Track request rate, error rate, and p95 latency per endpoint or agent tool call.
