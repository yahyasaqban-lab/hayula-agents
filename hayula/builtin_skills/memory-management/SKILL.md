---
name: memory-management
description: Create, update, audit, or delete durable personal and project memory. Load for explicit remember/forget requests and clearly durable user-owned context (stable preferences, recurring workflows, project conventions). Enforces the privacy gate and deletion confirmation.
---

# Memory Management & Privacy Gate

Maintain clean, durable, user-owned context across sessions in the agent's local memory store (`memory.db`, `~/.hayula/`, or `hayula-siyaq` bullets).

## Eligibility Rules (Decide Before Writing)

- **Save:** explicit requests to persist non-sensitive durable facts; stable user preferences (language, style, tools); recurring workflows; project conventions, ports, architecture, and acronyms.
- **Do not save:**
  - Generic public facts easily looked up unless the user explicitly asks to keep a curated reference.
  - Transient/time-sensitive state (today's prices, temporary build failures, one-off chat chatter) or anything marked temporary/do-not-save.
  - **Tier-2 Always-Forbidden Data (never persist, even if asked):** passwords, API keys, tokens, JWTs, private keys, banking/IBAN/payment card numbers, government/civil/passport IDs. The deterministic `MemoryGuard` enforces this in code; never bypass it or store raw values.
  - **Tier-1 Sensitive Personal Data:** medical/health details, religious/political beliefs, biometrics, or private relationship data — never store implicitly; require explicit opt-in and keep neutral operational constraints only when safe.
- **Mixed requests:** strip ineligible/sensitive items first, then persist only the safe durable remainder.

## Updates, Conflicts & Deletions

- **Update vs. duplicate:** check existing memory before writing; update or merge stale entries instead of appending duplicates.
- **Conflicts:** if a new fact contradicts stored memory on a high-impact detail, confirm which version is current before overwriting.
- **Deletion confirmation:** never delete broad memory topics or multiple entries without stating the exact scope in plain user-facing labels and receiving explicit confirmation.
- **Truthful reporting:** only say something was saved or deleted after the write/delete tool succeeds; never echo secret values in explanations.
- **Memory vs. Reality:** treat stored memory as helpful context, never as a substitute for inspecting live files or running commands.
