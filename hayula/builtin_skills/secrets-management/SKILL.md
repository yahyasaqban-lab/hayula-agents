---
name: secrets-management
description: Store, use, rotate and clean up API keys, tokens, passwords and certificates safely. Use when code needs credentials, when setting up environment files or CI secrets, or when a secret may have leaked into code, logs or chat.
---
# Secrets management

## Rules

- Never write a real secret into code, commits, logs, tickets, prompts, memory or skill files.
- Never print one. To check it exists: `test -n "$API_KEY" && echo set`.
- Pass secrets by file, environment or stdin, not as command arguments, which appear in process lists and shell history.
- One credential per service and environment, with the narrowest scope and an expiry.
- If a user pastes a secret in chat, do not repeat it. Advise rotating it.

## Where to keep them

| Setting | Use |
|---|---|
| Personal machine | OS keychain or a password manager CLI |
| Small self-hosted setup | SOPS with age, encrypted files in Git |
| Several services or people | Vault or OpenBao, self-hosted |
| CI | The platform's secret store, limited to protected branches |
| Containers | Mounted secret files, not image layers or build arguments |

For local development, use `.env` with `chmod 600`, listed in `.gitignore`, plus a committed `.env.example` holding names only.

Environment variables leak through crash reports, child processes and debug pages. Prefer mounted files for high-value secrets.

## Code pattern

Load at startup, fail clearly when missing, and name the variable without its value:

```python
import os

def require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"Missing required setting: {name}")
    return value
```
Redact in the logger itself, so one forgotten call does not leak.

## Prevent

```bash
gitleaks git .          # history
gitleaks dir .          # working files
```
Add it as a pre-commit hook and in CI. Redact its reports, since findings contain the secrets.

## Rotate

Create the new one, deploy it, confirm it is used, revoke the old one, confirm the old one fails. Keep an inventory: name, owner, scope, location, expiry, rotation steps. Never put values in it.

## Leaked secret

1. **Revoke or rotate now.** Deleting the commit is not enough; assume it was copied.
2. Check the provider's logs for use since the leak.
3. Replace it everywhere it was used.
4. Then clean history if worthwhile. Rewriting shared history needs the team's agreement.
5. Record the cause and add the missing check. If it was used, follow `incident-response`.
