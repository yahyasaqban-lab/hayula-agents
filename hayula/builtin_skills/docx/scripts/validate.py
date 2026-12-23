#!/usr/bin/env python3
"""Validate OOXML (.docx / .pptx / .xlsx) archive and XML well-formedness."""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path


def validate_ooxml(path: Path) -> int:
    if not path.is_file():
        print(f"Error: file not found: {path}", file=sys.stderr)
        return 2

    try:
        with zipfile.ZipFile(path, "r") as zf:
            bad = zf.testzip()
            if bad is not None:
                print(f"Error: corrupt zip entry: {bad}", file=sys.stderr)
                return 1
            names = zf.namelist()
            if "[Content_Types].xml" not in names:
                print("Error: missing [Content_Types].xml", file=sys.stderr)
                return 1
            for name in names:
                if name.endswith(".xml") or name.endswith(".rels"):
                    try:
                        ET.fromstring(zf.read(name))
                    except ET.ParseError as exc:
                        print(f"XML error in {name}: {exc}", file=sys.stderr)
                        return 1
    except zipfile.BadZipFile as exc:
        print(f"Error: invalid zip archive: {exc}", file=sys.stderr)
        return 1

    print(f"OK: {path} passed OOXML archive and XML validation.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: validate.py <file.docx|file.pptx|file.xlsx>", file=sys.stderr)
        sys.exit(2)
    sys.exit(validate_ooxml(Path(sys.argv[1])))
