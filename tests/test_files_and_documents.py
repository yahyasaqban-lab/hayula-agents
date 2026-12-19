import os
import time
import zipfile

import pytest

from hayula.safety import AllowAll
from hayula.tools import ToolContext, Workspace, build_tools


def _tools(cfg):
    ctx = ToolContext(config=cfg, workspace=Workspace(cfg["execution"]["workspace"]), approver=AllowAll())
    return ctx, {t.name: t for t in build_tools(ctx)}


# ---------------------------------------------------------------------------
# edit_file
# ---------------------------------------------------------------------------


def test_edit_replaces_unique_text(cfg):
    ctx, tools = _tools(cfg)
    (ctx.workspace.root / "app.py").write_bytes(("a = 1\nb = 2\nc = 3\n").encode("utf-8"))
    r = tools["edit_file"].run({"path": "app.py", "old_text": "b = 2", "new_text": "b = 20"})
    assert r.ok and "line 2" in r.output
    assert (ctx.workspace.root / "app.py").read_text() == "a = 1\nb = 20\nc = 3\n"


def test_edit_refuses_ambiguous_and_missing_text(cfg):
    ctx, tools = _tools(cfg)
    f = ctx.workspace.root / "x.txt"
    f.write_bytes(("hi\nhi\n").encode("utf-8"))
    r = tools["edit_file"].run({"path": "x.txt", "old_text": "hi", "new_text": "yo"})
    assert not r.ok and "2 times" in r.output
    assert f.read_text() == "hi\nhi\n"
    r = tools["edit_file"].run({"path": "x.txt", "old_text": "hi", "new_text": "yo", "replace_all": True})
    assert r.ok and f.read_text() == "yo\nyo\n"
    r = tools["edit_file"].run({"path": "x.txt", "old_text": "nope", "new_text": "z"})
    assert not r.ok and "not found" in r.output
    assert not tools["edit_file"].run({"path": "x.txt", "old_text": "", "new_text": "z"}).ok
    assert not tools["edit_file"].run({"path": "missing.txt", "old_text": "a", "new_text": "b"}).ok


def test_edit_hints_at_whitespace_mismatch(cfg):
    ctx, tools = _tools(cfg)
    (ctx.workspace.root / "s.py").write_bytes(("def f():\n    return  1\n").encode("utf-8"))
    r = tools["edit_file"].run({"path": "s.py", "old_text": "return 1", "new_text": "return 2"})
    assert not r.ok and "different spacing" in r.output


def test_edit_keeps_crlf_and_arabic(cfg):
    ctx, tools = _tools(cfg)
    f = ctx.workspace.root / "win.txt"
    f.write_bytes("مرحبا\r\nسطر ثاني\r\n".encode("utf-8"))
    r = tools["edit_file"].run({"path": "win.txt", "old_text": "مرحبا\nسطر", "new_text": "أهلاً\nسطر"})
    assert r.ok, r.output
    assert f.read_bytes() == "أهلاً\r\nسطر ثاني\r\n".encode("utf-8")


def test_edit_stays_in_workspace(cfg, tmp_path):
    _, tools = _tools(cfg)
    outside = tmp_path / "o.txt"
    outside.write_bytes(("keep").encode("utf-8"))
    r = tools["edit_file"].run({"path": str(outside), "old_text": "keep", "new_text": "gone"})
    assert not r.ok and outside.read_text() == "keep"


def test_parallel_edits_to_one_file_all_land(cfg):
    from hayula.providers import ToolCall
    from hayula.tools import run_tool_calls

    ctx, tools = _tools(cfg)
    f = ctx.workspace.root / "many.txt"
    f.write_bytes(("".join(f"line{i}\n" for i in range(8))).encode("utf-8"))
    calls = [ToolCall(id=str(i), name="edit_file",
                      arguments={"path": "many.txt", "old_text": f"line{i}\n", "new_text": f"LINE{i}\n"})
             for i in range(8)]
    results = run_tool_calls(tools, calls, parallel=True)
    assert all(res.ok for _, res, _ in results)
    assert f.read_text() == "".join(f"LINE{i}\n" for i in range(8))


# ---------------------------------------------------------------------------
# find_files / search_files
# ---------------------------------------------------------------------------


def _tree(root):
    files = {
        "src/main.py": "print('hello')\n# TODO: tidy\n",
        "src/util/helpers.py": "def helper():\n    return 'Hello'\n",
        "docs/readme.md": "# مرحبا\nTODO write docs\n",
        "node_modules/pkg/index.js": "TODO ignored\n",
        ".git/config": "TODO ignored\n",
        "image.png": "\x00\x01binary TODO",
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes((text).encode("utf-8"))


def test_find_files_globs(cfg):
    ctx, tools = _tools(cfg)
    _tree(ctx.workspace.root)
    out = tools["find_files"].run({"pattern": "*.py"}).output.splitlines()
    assert sorted(out) == ["src/main.py", "src/util/helpers.py"]
    assert tools["find_files"].run({"pattern": "src/*.py"}).output.splitlines() == ["src/main.py"]
    assert tools["find_files"].run({"pattern": "src/**/*.py"}).output.count(".py") == 2
    assert "index.js" not in tools["find_files"].run({"pattern": "*.js"}).output  # node_modules skipped
    assert "No files" in tools["find_files"].run({"pattern": "*.rs"}).output
    assert tools["find_files"].run({"pattern": "*.md", "path": "docs"}).output == "readme.md"


def test_find_files_newest_first(cfg):
    ctx, tools = _tools(cfg)
    root = ctx.workspace.root
    (root / "old.txt").write_bytes(("1").encode("utf-8"))
    (root / "new.txt").write_bytes(("2").encode("utf-8"))
    past = time.time() - 3600
    os.utime(root / "old.txt", (past, past))
    assert tools["find_files"].run({"pattern": "*.txt"}).output.splitlines() == ["new.txt", "old.txt"]


def test_search_files(cfg):
    ctx, tools = _tools(cfg)
    _tree(ctx.workspace.root)
    out = tools["search_files"].run({"query": "TODO"}).output
    assert "src/main.py:2: # TODO: tidy" in out and "docs/readme.md:2:" in out
    assert "node_modules" not in out and ".git" not in out and "image.png" not in out
    assert out.strip().endswith("2 matches in 2 files")
    out = tools["search_files"].run({"query": "hello", "ignore_case": True, "glob": "*.py"}).output
    assert "main.py:1" in out and "helpers.py:2" in out
    assert "مرحبا" in tools["search_files"].run({"query": "مرحبا"}).output
    assert "def helper" in tools["search_files"].run({"query": r"def \w+\(", "regex": True}).output
    assert "No matches" in tools["search_files"].run({"query": "def \\w+(", "regex": False}).output
    bad = tools["search_files"].run({"query": "(", "regex": True})
    assert not bad.ok and "regular expression" in bad.output
    one = tools["search_files"].run({"query": "return", "path": "src/util/helpers.py"}).output
    assert one.startswith("helpers.py:2:")


def test_search_limits_results(cfg):
    ctx, tools = _tools(cfg)
    (ctx.workspace.root / "big.txt").write_bytes(("x\n" * 50).encode("utf-8"))
    out = tools["search_files"].run({"query": "x", "max_results": 5}).output
    assert out.count("big.txt:") == 5 and "50 matches in 1 files (showing the first 5)" in out


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------

CT = '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'
NS_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
NS_R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
NS_A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
NS_P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
NS_S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
RELS = '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{}</Relationships>'


def _rel(rid, target):
    return f'<Relationship Id="{rid}" Type="x" Target="{target}"/>'


def _zip(path, parts):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", CT)
        for name, data in parts.items():
            z.writestr(name, data)


def _para(text, style=None, numbered=False):
    ppr = ""
    if style or numbered:
        ppr = "<w:pPr>" + (f'<w:pStyle w:val="{style}"/>' if style else "") + \
              ("<w:numPr><w:numId w:val=\"1\"/></w:numPr>" if numbered else "") + "</w:pPr>"
    return f"<w:p>{ppr}<w:r><w:t xml:space=\"preserve\">{text}</w:t></w:r></w:p>"


def test_read_docx(cfg):
    ctx, tools = _tools(cfg)
    cell = lambda t: f"<w:tc>{_para(t)}</w:tc>"  # noqa: E731
    body = (_para("التقرير السنوي", "Heading1") + _para("First paragraph.") + _para("Item one", numbered=True)
            + f"<w:tbl><w:tr>{cell('Name')}{cell('Score')}</w:tr><w:tr>{cell('Sara')}{cell('95')}</w:tr></w:tbl>")
    _zip(ctx.workspace.root / "report.docx",
         {"word/document.xml": f"<w:document {NS_W}><w:body>{body}</w:body></w:document>"})
    out = tools["read_file"].run({"path": "report.docx"})
    assert out.ok, out.output
    assert "# التقرير السنوي" in out.output and "First paragraph." in out.output
    assert "- Item one" in out.output and "Name | Score" in out.output and "Sara | 95" in out.output


def test_read_pptx_in_presentation_order(cfg):
    ctx, tools = _tools(cfg)
    slide = lambda t: f"<p:sld {NS_P} {NS_A}><p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>{t}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>"  # noqa: E731
    _zip(ctx.workspace.root / "deck.pptx", {
        "ppt/presentation.xml": f'<p:presentation {NS_P} {NS_R}><p:sldIdLst><p:sldId id="1" r:id="rB"/>'
                                f'<p:sldId id="2" r:id="rA"/></p:sldIdLst></p:presentation>',
        "ppt/_rels/presentation.xml.rels": RELS.format(_rel("rA", "slides/slide1.xml") + _rel("rB", "slides/slide2.xml")),
        "ppt/slides/slide1.xml": slide("Second"),
        "ppt/slides/slide2.xml": slide("مقدمة"),
    })
    out = tools["read_file"].run({"path": "deck.pptx"}).output
    assert out.index("## Slide 1\nمقدمة") < out.index("## Slide 2\nSecond")


def test_read_xlsx(cfg):
    ctx, tools = _tools(cfg)
    sheet = (f'<worksheet {NS_S}><sheetData>'
             '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="C1" t="s"><v>1</v></c></row>'
             '<row r="2"><c r="A2" t="inlineStr"><is><t>الرياض</t></is></c><c r="B2"><v>3.5</v></c>'
             '<c r="C2" t="b"><v>1</v></c></row></sheetData></worksheet>')
    _zip(ctx.workspace.root / "data.xlsx", {
        "xl/workbook.xml": f'<workbook {NS_S} {NS_R}><sheets><sheet name="Sales" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": RELS.format(_rel("rId1", "worksheets/sheet1.xml")),
        "xl/sharedStrings.xml": f'<sst {NS_S}><si><t>City</t></si><si><r><t>Act</t></r><r><t>ive</t></r></si></sst>',
        "xl/worksheets/sheet1.xml": sheet,
    })
    out = tools["read_file"].run({"path": "data.xlsx"}).output
    assert "## Sheet: Sales" in out and "City |  | Active" in out and "الرياض | 3.5 | TRUE" in out


def _pdf(path, pages):
    """A minimal valid PDF with one line of Helvetica text per page."""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for text in pages:
        stream = f"BT /F1 18 Tf 72 720 Td ({text}) Tj ET".encode()
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream.decode()}\nendstream")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                    f"/Resources << /Font << /F1 3 0 R >> >> /Contents {len(objs)} 0 R >>")
        kids.append(f"{len(objs)} 0 R")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))


def test_read_pdf_and_page_ranges(cfg):
    ctx, tools = _tools(cfg)
    _pdf(ctx.workspace.root / "doc.pdf", ["Alpha page", "Beta page", "Gamma page"])
    out = tools["read_file"].run({"path": "doc.pdf"}).output
    assert "--- Page 1 of 3 ---\nAlpha page" in out and "Gamma page" in out
    two = tools["read_file"].run({"path": "doc.pdf", "pages": "2-3"}).output
    assert "Alpha" not in two and "Beta page" in two and "Gamma page" in two
    assert "Beta page" in tools["read_file"].run({"path": "doc.pdf", "pages": "2"}).output
    assert not tools["read_file"].run({"path": "doc.pdf", "pages": "9"}).ok
    assert not tools["read_file"].run({"path": "doc.pdf", "pages": "x"}).ok


def test_read_pdf_stops_at_char_budget(cfg):
    ctx, tools = _tools(cfg)
    _pdf(ctx.workspace.root / "long.pdf", [f"Page text number {i}" for i in range(1, 11)])
    out = tools["read_file"].run({"path": "long.pdf", "max_chars": 60}).output
    assert "Page 1 of 10" in out and "Page 10 of 10" not in out
    assert "read more with pages=" in out


def test_read_pdf_without_text_layer(cfg):
    ctx, tools = _tools(cfg)
    _pdf(ctx.workspace.root / "scan.pdf", [""])
    assert "scanned" in tools["read_file"].run({"path": "scan.pdf"}).output


@pytest.mark.parametrize("name", ["broken.docx", "broken.pdf"])
def test_damaged_documents_give_clear_errors(cfg, name):
    ctx, tools = _tools(cfg)
    (ctx.workspace.root / name).write_bytes(b"not really a document")
    r = tools["read_file"].run({"path": name})
    assert not r.ok and r.output


def test_legacy_formats_suggest_conversion(cfg):
    ctx, tools = _tools(cfg)
    (ctx.workspace.root / "old.doc").write_bytes(b"\xd0\xcf\x11\xe0")
    r = tools["read_file"].run({"path": "old.doc"})
    assert not r.ok and "--convert-to docx" in r.output


def test_read_text_with_offset(cfg):
    ctx, tools = _tools(cfg)
    (ctx.workspace.root / "n.txt").write_bytes(("1\n2\n3\n").encode("utf-8"))
    assert tools["read_file"].run({"path": "n.txt", "offset": 2}).output == "2\n3\n"
    assert not tools["read_file"].run({"path": "n.txt", "offset": 9}).ok
