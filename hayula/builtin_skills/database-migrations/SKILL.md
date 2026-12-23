---
name: database-migrations
description: Design and verify safe database schema migrations with rollback plans.
---

# Database Migrations Workflow

1. **Backward Compatibility:** Prefer additive changes (new nullable columns/tables) before dropping or renaming.
2. **Lock & Performance Safety:** Watch for table locks on large tables; add indexes concurrently where supported.
3. **Rollback Plan:** Always include a tested down-migration or safe recovery step.
