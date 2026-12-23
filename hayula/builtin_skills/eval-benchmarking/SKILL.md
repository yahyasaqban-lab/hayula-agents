---
name: eval-benchmarking
description: Run LLM-as-a-judge evals, golden-dataset benchmarks, and latency/token regression checks.
---

# Eval & Benchmarking Workflow

1. **Golden Dataset:** Maintain a versioned JSONL/CSV of inputs, expected outputs, and edge cases.
2. **Deterministic + Judge:** Combine exact/regex/schema assertions with rubric-based LLM-as-a-judge scoring.
3. **Track Regressions:** Log pass rate, p95 latency, and token cost per run before shipping prompt or model changes.
