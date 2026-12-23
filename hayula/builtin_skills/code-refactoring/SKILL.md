---
name: code-refactoring
description: "Execute safe, behavior-preserving multi-file refactors guided by tests, typecheckers, and LSP diagnostics."
---

# Code Refactoring Workflow

1. **Lock Down Baseline:** Run the existing test suite and typechecker/LSP diagnostics before editing. If critical paths lack coverage, add minimal characterization tests first.
2. **Small Atomic Steps:** Apply one structural change at a time (rename, extract function/module, simplify branches, remove dead code, break circular imports). Keep behavior changes separate from refactoring commits.
3. **Use Tooling:** Prefer LSP/AST-aware searches and edits to update all callers cleanly rather than blind string replacement. Leave unrelated comments and public API contracts intact.
4. **Verify Zero Regressions:** Re-run diagnostics, linters, and the full test suite after each major step, reviewing `git diff` to confirm minimal, clean changes.
