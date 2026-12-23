---
name: release-engineering
description: "Automate semantic versioning, changelogs, multi-platform CI release matrices, and SHA-256 artifact checksums."
---

# Release Engineering Workflow

1. **Sync Versions:** Choose the SemVer bump (`MAJOR.MINOR.PATCH`) and update every manifest together (`pyproject.toml`, `package.json`, `Cargo.toml`, `tauri.conf.json`, VS Code extension `package.json`).
2. **Changelog & Notes:** Update `CHANGELOG.md` (Keep a Changelog: `Added`, `Changed`, `Fixed`, `Security`) summarizing user-visible impact and any breaking migrations.
3. **Multi-OS CI Matrix:** Build reproducibly in CI across target OS/arch pairs, pin critical action versions, run smoke tests against built artifacts, and sign/notarize where configured.
4. **Checksums & Verification:** Generate `SHA256SUMS.txt` (`sha256sum * > SHA256SUMS.txt`) alongside release bundles and verify clean install/upgrade before tagging.
