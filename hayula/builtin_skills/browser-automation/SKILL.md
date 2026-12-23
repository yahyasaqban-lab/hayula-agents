---
name: browser-automation
description: Automate web navigation, form filling, scraping, and visual checks using Playwright or a connected browser.
---

# Browser Automation Workflow

1. **Prefer APIs/CLI First:** If a CLI or REST API exists for the task, use it before opening a browser.
2. **Deterministic Selectors:** Use `data-testid`, ARIA roles, or stable text selectors; wait for network/DOM idle rather than fixed sleeps.
3. **Safety:** Never bypass CAPTCHAs, 2FA, or paywalls; pause and ask the user when authentication or payment is required.
