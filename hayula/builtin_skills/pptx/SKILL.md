---
name: pptx
description: Create, inspect, edit, and visually verify PowerPoint presentations (.pptx, .potx).
---

# PPTX Workflow

## Creation & Layout
- Use `pptxgenjs` (Node) or `python-pptx` (Python).
- Use widescreen 16:9 (`13.333 × 7.5 in`) unless specified otherwise.
- Limit slides to 1 core message, ample whitespace, max 4–6 concise bullets, and high-contrast typography (minimum 12–14pt body, 24–32pt titles).
- Never let text boxes overlap footers or slide edges.

## Mandatory Verification
1. Validate OOXML archive, XML well-formedness, and slide relationships:
   `python3 scripts/validate.py [--json] deck.pptx`
2. Convert the deck to PDF:
   `libreoffice --headless --convert-to pdf deck.pptx`
3. Convert PDF pages to images:
   `pdftoppm -png -r 120 deck.pdf slide`
4. Generate a thumbnail grid or inspect each slide image to catch text overflow, overlapping shapes, or blank placeholders before finishing.
