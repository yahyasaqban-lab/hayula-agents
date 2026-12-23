---
name: accessibility-a11y
description: "Audit and build accessible web and mobile interfaces meeting WCAG 2.2 AA contrast, keyboard, ARIA, and RTL standards."
---

# Accessibility (WCAG 2.2 AA) Workflow

1. **Semantic Structure First:** Use native HTML landmarks (`<header>`, `<nav>`, `<main>`, `<button>`, `<label>`) before adding ARIA attributes. Ensure heading levels advance logically (`h1` → `h2` → `h3`).
2. **Keyboard & Focus:** Verify every interactive control is reachable via `Tab`, shows a visible `:focus-visible` ring, traps focus inside open modals, closes dialogs on `Escape`, and restores focus on close.
3. **Contrast & Perception:** Meet WCAG 2.2 AA minimums (`4.5:1` normal text, `3:1` large text and UI components/borders). Never convey state by color alone—pair color with text or icons.
4. **Forms, Screen Readers & RTL:** Bind inputs to `<label>`/`aria-describedby` error messages (`role="alert"` / `aria-live="polite"`), verify logical tab order in Arabic RTL (`dir="rtl"`), and test key flows with keyboard-only navigation and headless checks.
