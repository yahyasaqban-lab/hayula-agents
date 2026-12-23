---
name: docker-compose-ops
description: Debug multi-container Docker Compose stacks, healthchecks, volumes, and image sizes.
---

# Docker Compose Operations

1. **Inspect State:** Check `docker compose ps`, `docker compose logs --tail=100 <svc>`, and healthcheck status.
2. **Networking & Env:** Verify service DNS names, exposed ports, and `.env` variable interpolation (`docker compose config`).
3. **Slim & Safe:** Use multi-stage builds, non-root users, and `.dockerignore` to keep images small and secure.
