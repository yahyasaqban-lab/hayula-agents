---
name: ci-cd-debugging
description: Triage and fix failing CI/CD pipelines, GitHub Actions workflows, and Docker builds.
---

# CI/CD Debugging Workflow

1. **Read the Failing Step:** Inspect the exact failing job log and exit code, not just the summary.
2. **Reproduce Locally:** Run the same build/test command in the local environment or container.
3. **Fix & Validate:** Patch the workflow, lockfile, or environment config and re-run the check.
