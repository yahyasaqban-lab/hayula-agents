---
name: subagent-orchestration
description: Split independent tasks across parallel subagents and merge results cleanly.
---

# Subagent Orchestration

1. **Decompose:** Split only truly independent workstreams; keep tightly coupled edits in one agent.
2. **Clear Briefs:** Give each worker exact file ownership, constraints, and what "done" looks like.
3. **Integrate & Verify:** Review all worker outputs and run final integration tests before finishing.
