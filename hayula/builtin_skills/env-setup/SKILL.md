---
name: env-setup
description: Detect project toolchains, install dependencies, and verify builds and tests.
---

# Environment Setup Workflow

1. **Detect Stack:** Check `pyproject.toml`, `package.json`, `Cargo.toml`, `go.mod`, or `Dockerfile`.
2. **Install Cleanly:** Use the project's lockfile and virtual environment; avoid polluting global system packages.
3. **Verify:** Run a quick build or smoke test to confirm the environment is ready.
