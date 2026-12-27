---
name: browser-automation
description: Automate web navigation, form filling, scraping, and visual checks using Playwright or a connected browser.
---

# Browser Automation Workflow

1. **Prefer APIs/CLI First:** If a CLI or REST API exists for the task, use it before opening a browser.
2. **Use the Playwright Runtime (`browser_action`):**
   - Start with `browser_action(action="navigate", url="...")` followed by `browser_action(action="snapshot")` to inspect headings and interactive selectors (`[data-testid]`, `#id`, `[aria-label]`).
   - Drive pages with `click`, `fill`, `type`, `press`, `select`, `scroll`, `wait_for`, `text`, and `screenshot` (saved inside the workspace).
   - Call `browser_action(action="close")` when done to release Chromium.
3. **Deterministic Selectors:** Use `data-testid`, ARIA roles, or stable text selectors; wait for network/DOM idle (`wait_for`) rather than fixed sleeps.
4. **Safety:** Never bypass CAPTCHAs, 2FA, or paywalls; pause and ask the user when authentication or payment is required.
