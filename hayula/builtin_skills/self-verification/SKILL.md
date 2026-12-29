---
name: self-verification
description: Enforce deterministic proof before claiming completion using Hayula's verification ledger, red proofs, handoff checkpoints, and finish gate.
---

# Self-Verification Gate

"Done" is evidence on disk, never an assertion in chat.

1. **Register checks (`verify/ledger.tsv`):** For each core behavior or invariant, register a check with `verify_add` (or `hayula verify add <id> --property "..." --covers "<files>" --command "<cmd>"`).
2. **Prove checks catch bugs (Red Proof):** Whenever adding a new invariant check, verify it fails on a planted defect (`verify_red` or `hayula verify red <id>`), then fix and run green.
3. **Run after final edit:** Execute `verify_run` (or `hayula verify run`) after the last code change. Any edit to covered files automatically marks the check `stale` via its SHA-256 `covers_hash`.
4. **Checkpoint long runs:** Before switching stages or compacting context, call `write_handoff` so `.hayula/HANDOFF.md` captures done items, blockers, and next steps.
5. **Pass the Finish Gate:** Run `hayula verify finish` (or `--verify` / `--judge`) to confirm zero `broken`/`stale`/`unchecked` rows and zero open blocker/major judge findings, generating `.hayula/REPORT.html`.
6. **Report accurately:** Never claim tests pass without observing exit code `0`. State exact commands run, live ledger states, and any remaining gaps or waivers.
