# Security Policy

Hayula Agents runs commands and writes files on your machine, so security reports are taken seriously.

## Supported versions

| Version | Supported |
|---------|-----------|
| 3.0.x   | ✅ |
| < 3.0   | ❌ (the 2.x dashboard had a shell endpoint; please upgrade) |

## Reporting a vulnerability

Please **don't open a public issue**. Report it privately through
[GitHub's private vulnerability reporting](https://github.com/yahyasaqban-lab/hayula-agents/security/advisories/new)
(Security tab → *Report a vulnerability*).

Include what you can: the version (`hayula --version`), your OS, steps to reproduce, and what an attacker could do.
You'll get a reply as soon as possible. Once a fix is released, you'll be credited in the advisory unless you'd rather not be.

## In scope

- The dashboard: authentication, the `Host` check, anything reachable from a browser or another machine
- Bypassing the approval policy or the workspace boundary (files outside the workspace folder)
- Escaping the Docker sandbox through Hayula's own configuration
- Installers: checksum verification, download sources
- API keys leaking from `secrets.env`, the keyring, logs or run traces

## Out of scope

- Prompt injection that only leads to a command you were asked to approve and approved
- Anything with `safety.approval: never` or `--yes`, which turn approvals off by design
- Bugs in model providers or MCP servers you connect
