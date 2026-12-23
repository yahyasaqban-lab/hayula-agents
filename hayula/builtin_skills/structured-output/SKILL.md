---
name: structured-output
description: Design JSON Schemas, grammars, and validation loops for reliable structured LLM outputs.
---

# Structured Output Workflow

1. **Strict Schema:** Define a minimal, flat JSON Schema (`pydantic` / `zod` / GBNF grammar) with explicit required fields.
2. **Validate & Retry:** Parse and validate outputs programmatically; feed exact schema errors back on retry.
3. **Keep Enums Tight:** Use explicit `enum` values for routing/classification fields to prevent drift.
