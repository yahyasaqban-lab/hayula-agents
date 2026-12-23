---
name: pdf-reading
description: Safely inspect and extract text, tables, or page images from PDFs on disk without flooding context.
---

# Disk PDF Reading Workflow

1. **Check Metadata First:** Check page count and file size with `pdfinfo` or `pypdf` before extracting.
2. **Extract Selectively:** Pull specific page ranges (`pdftotext -f 1 -l 5`) or tables (`pdfplumber`) rather than dumping a 200-page PDF into stdout.
3. **Scanned PDFs:** Render target pages with `pdftoppm -png -r 150` and run OCR (`pytesseract`) or inspect images.
