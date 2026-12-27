---
name: pdf
description: Extract text/tables from PDFs, merge/split/rotate pages, fill forms, and generate polished PDFs.
---

# PDF Workflow

## Reading & Extraction
- Bulk text: `pypdf` or `pdftotext`
- Tables & layout: `pdfplumber` or `camelot-py`
- Scanned PDFs: render with `pdf2image` / `pypdfium2` and run `pytesseract` OCR (`ara`, `eng` installed).

## Manipulation & Forms
- Merge/split/reorder/rotate pages directly with `pypdf` — never recreate an existing PDF from extracted text.
- For interactive AcroForm PDFs: inspect field names/types first, clone with `PdfWriter(clone_from=input_pdf)`, update field values, and set `/NeedAppearances` to true.

## Validation & Visual QA
1. Run structural validation first: `python3 scripts/validate.py [--json] file.pdf` (verifies PDF header/EOF, page count, encryption, AcroForm fields, and text extractability).
2. Render key pages (`pdftoppm -png -r 150 file.pdf check`) and inspect visually to confirm margins, fonts, RTL/Arabic shaping, and form alignment.
