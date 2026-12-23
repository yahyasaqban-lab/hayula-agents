---
name: i18n-localization
description: Localize apps and documents for RTL/Arabic and LTR languages with proper shaping and QA.
---

# i18n & RTL Localization

1. **Externalize Strings:** Keep all UI copy in locale files; avoid hardcoded strings or concatenated sentences.
2. **RTL Support:** Use logical CSS properties (`margin-inline-start`, `padding-inline-end`) and `dir="rtl"` for Arabic.
3. **Visual QA:** Verify Arabic font rendering, bidirectional text (numbers/URLs inside RTL), and zero clipped labels.
