---
name: webhook-handler
description: Build idempotent webhook endpoints with signature verification and retry handling.
---

# Webhook Handler Standards

1. **Verify Signatures First:** Validate HMAC/Ed25519 signatures against the raw request body before parsing JSON.
2. **Idempotency:** Deduplicate by event ID (`INSERT ... ON CONFLICT DO NOTHING` or Redis key) to handle retries safely.
3. **Fast Ack:** Return `2xx` quickly and offload heavy work to a background queue.
