---
name: llm-gateway-failover
description: "Build resilient multi-provider LLM routing with timeouts, exponential backoff, circuit breakers, and local-to-cloud failover."
---

# LLM Gateway & Failover Workflow

1. **Order Fallback Chain:** Define explicit priority from cheapest/local to cloud backup (e.g., local `llama.cpp`/Ollama gateway → primary cloud API → secondary cloud provider), mapping equivalent model tiers and context limits per route.
2. **Retry Only Transient Errors:** Retry `429`, `502`, `503`, `504`, and connection timeouts with bounded exponential backoff + jitter (respect `Retry-After`). Fail fast on `400`, `401`, and `403` without looping.
3. **Circuit Breaker & Streaming:** Track per-provider consecutive failures and open the circuit temporarily (cooldown + half-open probe) so dead endpoints do not stall every request. For SSE streams, handle errors before the first byte by transparently failing over; after bytes have streamed, emit a structured error event instead of mixing two providers.
4. **Telemetry Without Secrets:** Log provider, model, status code, retry count, latency, and token usage—never log API keys, auth headers, or raw private prompts. Verify failover paths with mocked `429`/timeout tests.
