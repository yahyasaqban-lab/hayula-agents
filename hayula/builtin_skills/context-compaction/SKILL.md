---
name: context-compaction
description: Summarize long agent sessions into compact state without losing file paths or key decisions.
---

# Context Compaction

1. **Preserve Anchors:** Keep exact file paths, symbol names, branch names, and failing/passing test commands.
2. **Drop Noise:** Discard verbose tool logs and superseded intermediate attempts.
3. **Next Actions:** End with a crisp 1–3 item checklist of what remains.
