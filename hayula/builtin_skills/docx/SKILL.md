---
name: docx
description: Create, read, edit, and validate Microsoft Word documents (.docx, .dotx).
---

# DOCX Workflow

## Creation & Editing
- Use `python-docx` (Python) or `docx` (Node) to build structured documents with clean styles, margins, headers/footers, and table borders.
- Keep styling consistent: define reusable heading, body, and caption styles rather than inline formatting on every paragraph.
- For complex OOXML edits (comments, tracked changes, redlining), unpack the `.docx` archive, inspect/edit the XML directly, and repack cleanly.

## Mandatory Verification
1. Validate XML integrity before returning the file.
2. Convert to PDF via LibreOffice headless:
   `libreoffice --headless --convert-to pdf output.docx`
3. Render pages to PNG with `pdftoppm -png -r 150 output.pdf page` and visually inspect at least page 1, a middle content page, and the final page for layout shifts, orphaned headings, or clipped tables.
