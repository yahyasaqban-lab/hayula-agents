#!/usr/bin/env python3
"""Recalculate an .xlsx workbook via LibreOffice headless and check for formula errors."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ERROR_TOKENS = ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!")


def recalc_and_check(xlsx_path: Path) -> int:
    if not xlsx_path.is_file():
        print(f"Error: file not found: {xlsx_path}", file=sys.stderr)
        return 2

    soffice = shutil.which("libreoffice") or shutil.which("soffice")
    if not soffice:
        print("Error: libreoffice/soffice not found in PATH", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory() as tmpdir:
        res = subprocess.run(
            [soffice, "--headless", "--convert-to", "xlsx", "--outdir", tmpdir, str(xlsx_path)],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            print(res.stderr or res.stdout, file=sys.stderr)
            return res.returncode

        out_file = Path(tmpdir) / xlsx_path.name
        shutil.copy2(out_file, xlsx_path)

    try:
        import openpyxl
    except ImportError:
        print("Recalculated via LibreOffice (install openpyxl to scan for formula errors).")
        return 0

    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    errors: list[str] = []
    for sheet in wb.worksheets:
        for row in sheet.iter_rows(values_only=False):
            for cell in row:
                val = cell.value
                if isinstance(val, str) and any(tok in val for tok in ERROR_TOKENS):
                    errors.append(f"{sheet.title}!{cell.coordinate}: {val}")

    if errors:
        print("Formula errors found:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print(f"OK: {xlsx_path} recalculated with 0 formula errors.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: recalc.py <workbook.xlsx>", file=sys.stderr)
        sys.exit(2)
    sys.exit(recalc_and_check(Path(sys.argv[1])))
