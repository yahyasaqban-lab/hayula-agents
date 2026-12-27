---
name: sanitize-knowledge
description: Audit and sanitize persistent memory or knowledge files by finding sensitive data (P0), stale/conflicting/duplicate facts (P1), and low-reuse clutter (P2), then applying only user-approved minimal fixes.
---

# Sanitize Knowledge & Memory

Review stored memory (`memory.db`, `hayula-siyaq` bullets, or project knowledge files), surface prioritized findings, and apply only changes the user approves.

## 1. Inventory & Audit

1. Inspect the full set of memory entries (or run `MemoryStore.audit()` / `Remember.audit_bullets()`).
2. If memory is empty, say so plainly and create nothing.
3. Classify findings strictly by impact:
   - **P0 (Unsafe / Wrong Answers):** secrets, credentials, tokens, banking/IBAN/card data, government IDs, or direct high-impact factual errors. **Treat sensitive values as tainted: never repeat or echo the secret value in findings or questions — report only location/ID and category.**
   - **P1 (Retrieval Blockers / Conflicts):** contradicting current-state claims, near-duplicates, empty entries, broken topic links, or stale roles/ports/versions.
   - **P2 (Low-Reuse Clutter):** transient chat leftovers ("today only", one-off debug notes), vague fragments lacking actionable context.

## 2. Language Preservation

- Preserve each entry's original language (e.g., Arabic entries stay Arabic, English entries stay English).
- Never bulk-translate mixed Arabic/English memory just for consistency, and never alter proper nouns, code identifiers, dates, or source URLs.

## 3. Review Before Mutating

1. Present a one-sentence health summary followed by at most **8 findings** ordered `P0 → P1 → P2`.
2. For each finding, state the exact ID/file, the risk, and the smallest proposed fix.
3. Ask the user to approve: (a) P0 fixes only, (b) P0 + safe P1 line edits, (c) review item by item, or (d) report only. Never bundle topic deletions or uncertain merges into a generic "safe cleanup" option.

## 4. Scoped Execution & Verification

- Apply only the exact approved edits. Leave adjacent facts, provenance links, and dates untouched.
- Re-run the audit after applying edits and summarize what changed, what survived, and any unresolved conflicts needing user input.
