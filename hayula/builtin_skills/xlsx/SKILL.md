---
name: xlsx
description: Open, analyze, build, and recalculate Excel spreadsheets (.xlsx, .xlsm, .csv).
---

# XLSX Workflow

## Design Standards
- Use `openpyxl` for styled, multi-tab workbooks (`Summary`, `Data`, `Calculations`) and `pandas` for heavy data aggregation first.
- Use **real Excel formulas** (`SUM`, `AVERAGE`, `IFERROR`, `INDEX/MATCH`, `SUMIFS`), never hardcoded calculated totals.
- Apply clean styling: dark header fills with bold white text, subtle zebra striping, thin light-grey borders, explicit number formats (`#,##0.00`, `0.0%`, `yyyy-mm-dd`), adjusted column widths, frozen header panes, and autofilters.
- Add native charts (`openpyxl.chart`) on the Summary tab when trends or breakdowns matter.

## Mandatory Formula Recalculation
OpenPyXL writes formulas without cached values. Always recalculate via LibreOffice before delivering:
`libreoffice --headless --convert-to xlsx --outdir /tmp/recalc output.xlsx`
Then inspect the recalculated workbook with `openpyxl(..., data_only=True)` to verify there are zero `#REF!`, `#DIV/0!`, `#VALUE!`, or `#NAME?` errors.
