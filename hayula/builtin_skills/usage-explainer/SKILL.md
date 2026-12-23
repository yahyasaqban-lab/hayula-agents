---
name: usage-explainer
description: Explain where an agent session's tokens, time or money went, in plain language, and suggest how to use less. Use when asked why a session was slow, expensive or hit a limit, or for a token usage breakdown.
---
# Usage explainer

## Get real numbers

Use the provider's usage fields, router logs or session trace. Do not guess. If only text is available, count with the model's own tokenizer and label the result an estimate. If nothing is available, say so.

Collect for each call: model, input, cached input, output, reasoning tokens, duration, tool name, retries.

## Avoid the usual mistakes

- **Input is re-sent every turn.** A 20,000-token file read at turn 3 of 30 is counted again in each later call, unless cached.
- Do not add cached tokens twice. Some APIs include them in input, others list them separately.
- Reasoning tokens may be included in output. Check.
- Include subagents and failed retries.
- Arabic often uses more tokens per word than English. The amount depends on the tokenizer.

## Group by cause

1. Fixed setup: system prompt, tool definitions, skills, memory
2. Files and documents
3. Tool results
4. Conversation history
5. Output and reasoning
6. Subagents
7. Waste: retries, repeated reads, loops

## Report

Lead with the answer: "About 60% came from one log file, re-sent on 22 turns."

Then one bar chart or small table with at most 6 rows, and up to 3 suggestions with estimated savings. Put raw numbers last. Mark every estimate.

For **local models** there is no per-token price. Report time (prompt processing and generation separately), peak memory, and energy if measured. Slow sessions usually come from reprocessing a long prompt, so check whether the prefix cache was used.

## Suggestions by cause

| Cause | Fix |
|---|---|
| Huge setup | Load tools and skills only when needed |
| Large files | Read parts; search first |
| Large tool results | Filter or save to a file, return a summary |
| Long history | Compact, or start a new session per task |
| Cache misses | Keep the start of the prompt identical; put changing text last |
| Too much output | Ask for edits instead of whole files |
| Costly model on easy work | Route simple tasks to a smaller model |

Do not blame the user, and do not suggest cuts that would lower quality without saying so.
