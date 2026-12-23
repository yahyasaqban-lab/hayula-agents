---
name: self-verification
description: Run linters, typechecks, and test suites as a mandatory gate before reporting completion.
---

# Self-Verification Gate

1. **Run Checks:** Execute the project's formatter, linter, typechecker, and unit/integration tests after the final edit.
2. **No Assumptions:** Never claim tests pass without running them and observing exit code `0`.
3. **Report Accurately:** State exact commands run and any remaining gaps or skipped checks.
