#!/usr/bin/env python3
"""Validate OOXML PowerPoint (.pptx / .potx) archive, XML, slide relationships, and slide content."""

from __future__ import annotations

import json
import posixpath
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
EMU_PER_INCH = 914400.0


def validate_pptx(path: Path) -> tuple[int, dict[str, Any]]:
    result: dict[str, Any] = {
        "file": str(path),
        "valid": False,
        "slides": 0,
        "empty_slides": [],
        "dimensions_in": None,
        "warnings": [],
        "errors": [],
    }

    if not path.is_file():
        result["errors"].append(f"file not found: {path}")
        return 2, result

    try:
        with zipfile.ZipFile(path, "r") as zf:
            bad = zf.testzip()
            if bad is not None:
                result["errors"].append(f"corrupt zip entry: {bad}")
                return 1, result

            names = set(zf.namelist())
            for required in ("[Content_Types].xml", "ppt/presentation.xml"):
                if required not in names:
                    result["errors"].append(f"missing required part: {required}")
                    return 1, result

            # Validate XML well-formedness across all XML and .rels parts
            parsed_xml: dict[str, ET.Element] = {}
            for name in sorted(names):
                if name.endswith(".xml") or name.endswith(".rels"):
                    try:
                        parsed_xml[name] = ET.fromstring(zf.read(name))
                    except ET.ParseError as exc:
                        result["errors"].append(f"XML error in {name}: {exc}")
                        return 1, result

            pres = parsed_xml["ppt/presentation.xml"]

            # Slide dimensions
            sld_sz = pres.find(f"{{{NS_P}}}sldSz")
            if sld_sz is not None:
                try:
                    cx = int(sld_sz.attrib["cx"]) / EMU_PER_INCH
                    cy = int(sld_sz.attrib["cy"]) / EMU_PER_INCH
                    result["dimensions_in"] = [round(cx, 3), round(cy, 3)]
                except (KeyError, ValueError):
                    pass

            # Build presentation relationship map
            rel_map: dict[str, str] = {}
            pres_rels = parsed_xml.get("ppt/_rels/presentation.xml.rels")
            if pres_rels is not None:
                for rel in pres_rels.findall(f"{{{NS_REL}}}Relationship"):
                    rid = rel.attrib.get("Id")
                    target = rel.attrib.get("Target", "")
                    if rid and target:
                        resolved = posixpath.normpath(posixpath.join("ppt", target.lstrip("/")))
                        if target.startswith("/"):
                            resolved = target.lstrip("/")
                        rel_map[rid] = resolved

            # Resolve ordered slides from sldIdLst (fallback to ppt/slides/slide*.xml)
            slide_parts: list[str] = []
            sld_id_lst = pres.find(f"{{{NS_P}}}sldIdLst")
            if sld_id_lst is not None:
                for sld_id in sld_id_lst.findall(f"{{{NS_P}}}sldId"):
                    rid = sld_id.attrib.get(f"{{{NS_R}}}id")
                    if not rid or rid not in rel_map:
                        result["errors"].append(f"dangling slide relationship id: {rid}")
                        return 1, result
                    target_part = rel_map[rid]
                    if target_part not in names:
                        result["errors"].append(f"missing slide part referenced by {rid}: {target_part}")
                        return 1, result
                    slide_parts.append(target_part)
            else:
                slide_parts = sorted(
                    n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml")
                )

            result["slides"] = len(slide_parts)
            if not slide_parts:
                result["warnings"].append("presentation contains 0 slides")

            for idx, sp in enumerate(slide_parts, start=1):
                root = parsed_xml[sp]
                texts = [t.text.strip() for t in root.iter(f"{{{NS_A}}}t") if t.text and t.text.strip()]
                if not texts:
                    result["empty_slides"].append(idx)

            if result["empty_slides"]:
                result["warnings"].append(
                    f"slides with no text runs: {result['empty_slides']}"
                )

    except zipfile.BadZipFile as exc:
        result["errors"].append(f"invalid zip archive: {exc}")
        return 1, result

    result["valid"] = True
    return 0, result


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    args = [a for a in argv[1:] if a != "--json"]
    if len(args) != 1:
        print("Usage: validate.py [--json] <deck.pptx>", file=sys.stderr)
        return 2

    code, info = validate_pptx(Path(args[0]))
    if as_json:
        print(json.dumps(info, indent=2))
        return code

    if code != 0:
        for err in info["errors"]:
            print(f"Error: {err}", file=sys.stderr)
        return code

    dims = f", {info['dimensions_in'][0]}x{info['dimensions_in'][1]}in" if info["dimensions_in"] else ""
    print(f"OK: {info['file']} passed PPTX validation ({info['slides']} slide(s){dims}).")
    for warn in info["warnings"]:
        print(f"Warning: {warn}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
