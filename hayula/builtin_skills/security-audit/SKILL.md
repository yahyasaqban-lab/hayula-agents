---
name: security-audit
description: Audit codebases for secrets, OWASP Top 10 vulnerabilities, and dependency risks.
---

# Security Audit Workflow

1. **Secrets & Config:** Scan for hardcoded keys, tokens, weak defaults, and permissive CORS/auth.
2. **Input & Auth:** Check for SQLi, XSS, SSRF, path traversal, command injection, and broken access control.
3. **Report:** List each finding with severity, exact file/line, exploit scenario, and concrete fix.
