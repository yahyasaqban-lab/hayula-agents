---
name: debugging
description: Systematic root-cause analysis for bugs, crashes, and unexpected behavior.
---

# Debugging Workflow

1. **Reproduce:** Confirm the exact failing command, input, or test case before editing code.
2. **Isolate:** Narrow down the failure via logs, stack traces, or binary search (`git bisect`).
3. **Fix & Verify:** Apply the minimal root-cause fix and add a regression test so it cannot recur.
