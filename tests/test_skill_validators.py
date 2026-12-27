"""Tests for bundled PDF and PPTX skill validation scripts."""

from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

BUILTIN_SKILLS = Path(__file__).resolve().parent.parent / "hayula" / "builtin_skills"
PDF_VALIDATOR = BUILTIN_SKILLS / "pdf" / "scripts" / "validate.py"
PPTX_VALIDATOR = BUILTIN_SKILLS / "pptx" / "scripts" / "validate.py"


def _minimal_pdf_bytes() -> bytes:
    return (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >> endobj\n"
        b"xref\n0 4\n"
        b"0000000000 65535 f \n"
        b"0000000009 00000 n \n"
        b"0000000058 00000 n \n"
        b"0000000115 00000 n \n"
        b"trailer << /Size 4 /Root 1 0 R >>\n"
        b"startxref\n190\n%%EOF\n"
    )


def _write_minimal_pptx(path: Path, *, include_slide: bool = True) -> None:
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        "</Types>"
    )
    presentation = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst>'
        '<p:sldSz cx="12192000" cy="6858000"/>'
        "</p:presentation>"
    )
    pres_rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" '
        'Target="slides/slide1.xml"/>'
        "</Relationships>"
    )
    slide1 = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        "<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>Hayula Deck</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld>"
        "</p:sld>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("ppt/presentation.xml", presentation)
        zf.writestr("ppt/_rels/presentation.xml.rels", pres_rels)
        if include_slide:
            zf.writestr("ppt/slides/slide1.xml", slide1)


def test_pdf_validator_accepts_valid_and_rejects_corrupt(tmp_path: Path):
    good = tmp_path / "good.pdf"
    good.write_bytes(_minimal_pdf_bytes())
    res = subprocess.run([sys.executable, str(PDF_VALIDATOR), "--json", str(good)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)
    assert data["valid"] is True
    assert data["pages"] == 1
    assert data["version"] == "1.4"

    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"NOT A PDF FILE")
    res_bad = subprocess.run([sys.executable, str(PDF_VALIDATOR), "--json", str(bad)], capture_output=True, text=True)
    assert res_bad.returncode == 1
    assert json.loads(res_bad.stdout)["valid"] is False


def test_pptx_validator_accepts_valid_and_rejects_dangling_slide(tmp_path: Path):
    good = tmp_path / "good.pptx"
    _write_minimal_pptx(good, include_slide=True)
    res = subprocess.run([sys.executable, str(PPTX_VALIDATOR), "--json", str(good)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)
    assert data["valid"] is True
    assert data["slides"] == 1
    assert data["empty_slides"] == []
    assert data["dimensions_in"] == [13.333, 7.5]

    broken = tmp_path / "broken.pptx"
    _write_minimal_pptx(broken, include_slide=False)
    res_bad = subprocess.run([sys.executable, str(PPTX_VALIDATOR), "--json", str(broken)], capture_output=True, text=True)
    assert res_bad.returncode == 1
    assert json.loads(res_bad.stdout)["valid"] is False


def test_new_skills_mermaid_ref_and_rich_ui_assets():
    repo = BUILTIN_SKILLS.parent.parent
    for name in ("sanitize-knowledge", "create-skill-from-knowledge", "rich-ui", "memory-management"):
        assert (BUILTIN_SKILLS / name / "SKILL.md").is_file()
    assert (BUILTIN_SKILLS / "diagrams" / "references" / "mermaid-grammar.md").is_file()

    dash = repo / "hayula" / "dashboard"
    assert (dash / "static" / "rich-ui.js").is_file()
    assert "/rich-ui.js" in (dash / "static" / "index.html").read_text(encoding="utf-8")
    assert "/rich-ui.js" in (dash / "server.py").read_text(encoding="utf-8")


def test_memory_store_privacy_guard_and_audit(tmp_path: Path):
    import pytest

    from hayula.memory import MemoryStore

    store = MemoryStore(tmp_path / "mem.db", project="p1")
    try:
        secret = "sk-1234567890abcdefghijklmnop"
        with pytest.raises(ValueError) as exc:
            store.add(f"My API key is {secret}")
        assert secret not in str(exc.value)
        assert store.recent() == []

        store.add("Prefer Arabic RTL output for all user briefs", ["prefs"])
        store.add(f"Legacy key {secret}", enforce_guard=False)
        audit = store.audit()
        assert audit["p0_count"] == 1
        assert secret not in str(audit)
    finally:
        store.close()


