#!/usr/bin/env python3
"""Validate PDF structure, page readability, encryption, AcroForm fields, and text extractability."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any


def validate_pdf(path: Path) -> tuple[int, dict[str, Any]]:
    result: dict[str, Any] = {
        "file": str(path),
        "valid": False,
        "engine": "stdlib",
        "version": None,
        "pages": 0,
        "encrypted": False,
        "form_fields": [],
        "text_chars": None,
        "warnings": [],
        "errors": [],
    }

    if not path.is_file():
        result["errors"].append(f"file not found: {path}")
        return 2, result

    raw = path.read_bytes()
    if not raw:
        result["errors"].append("empty file")
        return 1, result

    # PDF spec allows %PDF-x.y anywhere in the first 1024 bytes
    header_match = re.search(rb"%PDF-(\d+\.\d+)", raw[:1024])
    if not header_match:
        result["errors"].append("missing %PDF- header")
        return 1, result
    result["version"] = header_match.group(1).decode("ascii", errors="replace")

    if b"%%EOF" not in raw[-2048:]:
        result["warnings"].append("missing %%EOF marker near end of file")

    # Prefer pypdf if installed for full structural + page + AcroForm validation
    reader_cls = None
    for mod_name in ("pypdf", "PyPDF2"):
        try:
            mod = __import__(mod_name)
            reader_cls = getattr(mod, "PdfReader", None)
            if reader_cls is not None:
                result["engine"] = mod_name
                break
        except Exception:
            continue

    if reader_cls is not None:
        try:
            reader = reader_cls(str(path))
            result["encrypted"] = bool(getattr(reader, "is_encrypted", False))
            if result["encrypted"]:
                result["warnings"].append("PDF is encrypted; page text extraction skipped")
                result["valid"] = True
                return 0, result

            pages = reader.pages
            result["pages"] = len(pages)
            if result["pages"] == 0:
                result["errors"].append("PDF has 0 pages")
                return 1, result

            total_chars = 0
            for idx, page in enumerate(pages):
                try:
                    txt = page.extract_text() or ""
                    total_chars += len(txt.strip())
                except Exception as exc:
                    result["warnings"].append(f"page {idx + 1} text extraction error: {exc}")
            result["text_chars"] = total_chars
            if total_chars == 0:
                result["warnings"].append("no extractable text found (likely scanned/image-only PDF)")

            get_fields = getattr(reader, "get_fields", None)
            if callable(get_fields):
                fields = get_fields() or {}
                result["form_fields"] = sorted(str(k) for k in fields.keys())

            result["valid"] = True
            return 0, result
        except Exception as exc:
            result["errors"].append(f"PDF parse error ({result['engine']}): {exc}")
            return 1, result

    # Pure-stdlib structural validation fallback
    result["encrypted"] = b"/Encrypt" in raw
    page_hits = len(re.findall(rb"/Type\s*/Page\b(?!s)", raw))
    result["pages"] = page_hits
    if page_hits == 0:
        result["warnings"].append("no uncompressed /Type /Page objects found (may use object streams)")
    if b"%%EOF" not in raw:
        result["errors"].append("missing %%EOF trailer marker")
        return 1, result

    result["valid"] = True
    return 0, result


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    args = [a for a in argv[1:] if a != "--json"]
    if len(args) != 1:
        print("Usage: validate.py [--json] <file.pdf>", file=sys.stderr)
        return 2

    code, info = validate_pdf(Path(args[0]))
    if as_json:
        print(json.dumps(info, indent=2))
        return code

    if code != 0:
        for err in info["errors"]:
            print(f"Error: {err}", file=sys.stderr)
        return code

    summary = (
        f"OK: {info['file']} (PDF {info['version']}, {info['pages']} page(s), "
        f"engine={info['engine']}, forms={len(info['form_fields'])})"
    )
    print(summary)
    for warn in info["warnings"]:
        print(f"Warning: {warn}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
