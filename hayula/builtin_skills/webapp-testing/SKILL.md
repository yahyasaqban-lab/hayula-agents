---
name: webapp-testing
description: Test a web app you are building by running it in a real browser with Playwright. Use to verify a feature end to end, reproduce a UI bug, capture screenshots or console errors, or write browser tests. Not for automating third-party sites.
---
# Web app testing

## Quick check

1. Start the app and wait until it responds. Do not use a fixed sleep.
2. Open the page, capture console errors and failed requests, and take a screenshot.
3. **Look at the screenshot.** Passing assertions do not prove that the page looks right.
4. Interact, then check the result.

```python
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("requestfailed", lambda r: errors.append(f"{r.method} {r.url}"))

    page.goto("http://localhost:3000")
    page.get_by_label("Email").fill("test@example.com")
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()
    page.screenshot(path="dashboard.png", full_page=True)
    browser.close()
assert not errors, errors
```
Setup: `pip install playwright && playwright install chromium`. HTTP 4xx and 5xx answers are not `requestfailed`; listen to `response` for those.

## Reliable tests

- Find elements by role, label or text. Then test IDs. Avoid CSS paths and XPath.
- Use `expect(...)`, which waits. Never `sleep`. Avoid `networkidle` on apps that poll or stream.
- Each test makes its own data and passes alone, in any order.
- Mock outside services and the clock. Keep one test against the real integration.
- For AI features, mock the model in UI tests and check quality separately in `eval-benchmarking`.
- A flaky test is a bug. Find the race; do not add retries to hide it.

## What to cover

Start with the paths that lose money or data when broken. For each: the normal path, invalid input, server error, empty state, slow network, double click, refresh midway, back button, and access without permission.

Also check a 390 px wide screen, keyboard-only use, and Arabic with `dir="rtl"` if supported.

## When it fails

Record a trace with `context.tracing.start(screenshots=True, snapshots=True)`, stop it with `tracing.stop(path="trace.zip")`, and open it with `playwright show-trace trace.zip`. Decide first whether the app or the test is wrong. Never weaken an assertion just to get a pass.

## Safety

Use test accounts and a test database. Never run destructive flows against production. Stop only the servers you started.

## Report

What was tested, what passed, what failed with steps and a screenshot, and what was not covered.
