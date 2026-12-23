---
name: artifact-emulator
description: Visually inspect generated web pages, HTML artifacts, slide decks, or designs in a headless browser.
---

# Visual QA Loop

1. Serve the target file locally (e.g., `python3 -m http.server 8123` or `file://` URL).
2. Capture desktop (`1440×900`) and mobile (`390×844`) screenshots using Playwright (`chromium`).
3. Log and check browser `console.error`, uncaught `pageerror`, and failed network requests.
4. Inspect the screenshots for clipping, horizontal overflow, unreadable contrast, or broken fonts; fix defects and re-screenshot until clean.
