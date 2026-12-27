---
name: computer-use
description: Interact with desktop applications, windows, and OS-level UI safely and deterministically.
---

# Desktop / Computer Use Workflow

1. **CLI Over GUI:** Prefer shell commands or application APIs whenever possible; use GUI automation only when no CLI/API exists.
2. **Observe Before Acting:** For web UIs, use `browser_action(action="snapshot")` and `browser_action(action="screenshot")` to inspect state before clicking or typing; for desktop windows, capture window state first.
3. **Confirm Destructive Actions:** Ask the user before deleting files, sending messages/emails, or changing system settings.
