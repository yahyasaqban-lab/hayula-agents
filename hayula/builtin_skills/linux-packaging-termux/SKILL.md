---
name: linux-packaging-termux
description: "Write portable cross-platform installers, systemd services, Linux packages (.deb/.rpm), and Android Termux scripts."
---

# Linux Packaging & Termux Workflow

1. **Idempotent Installers:** Start Bash scripts with `set -euo pipefail`, support re-running safely, verify downloaded artifacts with SHA-256 checksums, and mirror core flows cleanly in PowerShell (`$ErrorActionPreference = 'Stop'`).
2. **Android / Termux Portability:** Detect Termux via `$TERMUX_VERSION` or `$PREFIX` (`/data/data/com.termux/files/usr`). Avoid hardcoding `/usr/bin`, `/tmp`, or `sudo`; use `pkg install`, `$TMPDIR`, and `#!/usr/bin/env bash`.
3. **Hardened `systemd` Services:** Prefer user units (`~/.config/systemd/user/`) when root is unnecessary. Set `Restart=on-failure`, explicit `EnvironmentFile=`, `NoNewPrivileges=true`, and `PrivateTmp=true` where compatible.
4. **Verify Packaging:** Lint shell scripts with `shellcheck install.sh` and `bash -n install.sh`. Test `.deb`/`.rpm` package metadata and `systemd-analyze verify <unit>.service` before shipping.
