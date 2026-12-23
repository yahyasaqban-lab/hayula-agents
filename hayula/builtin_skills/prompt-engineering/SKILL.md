---
name: prompt-engineering
description: "Design reliable system prompts, tool schemas, and few-shot examples optimized for both frontier and local open models."
---

# Prompt Engineering Workflow

1. **Keep Instructions Sharp:** Write concise, imperative rules placed near the start/end of the system prompt. Pair every critical "never do X" rule with the exact preferred action to take instead.
2. **Design Tool Schemas for Open Models:** Use flat, minimal parameter schemas with clear names, explicit enums, and short one-line docstrings. Provide a clean text/XML fallback tool-call format for smaller local models without native function calling.
3. **Use Targeted Examples:** Include 1–3 realistic few-shot examples only where formatting or decision boundaries drift; avoid bloated boilerplate that wastes context window on 4k–8k local models.
4. **Evaluate Changes:** Test prompt edits against a repeatable mini-eval (happy path, ambiguity, refusal/safety, tool selection) and keep changes only when pass rate improves.
