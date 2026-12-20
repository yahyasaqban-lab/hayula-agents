import zipfile
from xml.etree import ElementTree as ET

import pytest

from hayula import document_writer as dw
from hayula.safety import AllowAll
from hayula.tools import ToolContext, Workspace, build_tools

REPORT = """# Quarterly report

Sales grew **12%** this quarter, see [the dashboard](https://example.com/q4).

## Highlights

- New customers in Riyadh
  - Two enterprise deals
- Lower churn

1. Hire two engineers
2. Launch the Arabic app
   1. iOS first

| Region | Revenue | Growth |
|---|---|---|
| Riyadh | 1200 | 12% |
| Jeddah | 800 | 9% |

> Numbers are unaudited.

---

## الخلاصة

نمت المبيعات هذا الربع.
"""


def _tools(cfg):
    ctx = ToolContext(config=cfg, workspace=Workspace(cfg["execution"]["workspace"]), approver=AllowAll())
    return ctx, {t.name: t for t in build_tools(ctx)}


class _Parts(dict):
    def read(self, name):
        return self[name]

    def namelist(self):
        return list(self)


def _parts_are_well_formed(path):
    with zipfile.ZipFile(path) as z:
        assert z.namelist()[0] == "[Content_Types].xml"
        parts = _Parts((name, z.read(name)) for name in z.namelist())
    for name, data in parts.items():
        if name.endswith((".xml", ".rels")):
            ET.fromstring(data)  # raises on bad XML
    return parts


def test_markdown_blocks():
    blocks = dw.parse_markdown(REPORT)
    kinds = [b[0] for b in blocks]
    assert kinds.count("heading") == 3 and "table" in kinds and "break" in kinds and "quote" in kinds
    nums = [b for b in blocks if b[0] == "number"]
    assert [(b[1], b[3]) for b in nums] == [(0, 1), (0, 1), (1, 2)]  # the sub-list gets its own numbering
    table = next(b for b in blocks if b[0] == "table")[1]
    assert table[0] == ["Region", "Revenue", "Growth"] and len(table) == 3  # separator row dropped
    assert dw.is_rtl("نمت المبيعات") and not dw.is_rtl("Sales") and dw.is_rtl("  ١٢ - نمت")


def test_inline_runs():
    assert dw.inline_runs("a **b** *c* `d` [e](http://x)") == [
        ("a ", ""), ("b", "b"), (" ", ""), ("c", "i"), (" ", ""), ("d", "code"), (" ", ""), ("e", "link:http://x")]
    assert dw.inline_runs("snake_case_name stays") == [("snake_case_name stays", "")]


def test_create_docx_reads_back(cfg):
    ctx, tools = _tools(cfg)
    r = tools["create_document"].run({"path": "out/report.docx", "content": REPORT})
    assert r.ok and r.output.replace("\\", "/").startswith("Created out/report.docx") and "1 tables" in r.output
    path = ctx.workspace.root / "out" / "report.docx"
    z = _parts_are_well_formed(path)
    doc = z.read("word/document.xml").decode()
    assert "<w:bidi/>" in doc and "<w:rtl/>" in doc  # the Arabic section is right-to-left
    assert 'w:type="page"' in doc and "TargetMode=\"External\"" in z.read("word/_rels/document.xml.rels").decode()
    text = tools["read_file"].run({"path": "out/report.docx"}).output
    assert "# Quarterly report" in text and "## Highlights" in text
    assert "Riyadh | 1200 | 12%" in text and "- Lower churn" in text and "نمت المبيعات" in text


def test_create_xlsx_from_sheets_and_markdown(cfg):
    ctx, tools = _tools(cfg)
    sheets = {"Sales": [["Month", "Amount", "Date"], ["Jan", 100, "2026-01-31"], ["Feb", "250.5", "2026-02-28"],
                        ["Total", "=SUM(B2:B3)", None]],
              "مبيعات": [["الشهر", "المبلغ"], ["يناير", 5]]}
    r = tools["create_document"].run({"path": "data.xlsx", "sheets": sheets, "content": "# Extra\n\n| a | b |\n|-|-|\n| 1 | 2 |"})
    assert r.ok and "Sales (4 rows)" in r.output and "Extra (2 rows)" in r.output
    z = _parts_are_well_formed(ctx.workspace.root / "data.xlsx")
    s1 = z.read("xl/worksheets/sheet1.xml").decode()
    assert "<f>SUM(B2:B3)</f>" in s1 and "<v>250.5</v>" in s1 and 's="2"' in s1  # formula, number, date style
    assert 'state="frozen"' in s1
    assert 'rightToLeft="1"' in z.read("xl/worksheets/sheet2.xml").decode()
    text = tools["read_file"].run({"path": "data.xlsx"}).output
    assert "Jan | 100 | 2026-01-31" in text and "يناير" in text


def test_create_pptx_slides(cfg):
    ctx, tools = _tools(cfg)
    deck = "# Hayula 3.3\n## Documents for everyone\n\n# Agenda\n- Word\n- Excel\n  - formulas\n\n# Numbers\n| Q | Sales |\n|-|-|\n| Q1 | 10 |\n\n# الخطة\n- إطلاق التطبيق"
    r = tools["create_document"].run({"path": "deck.pptx", "content": deck})
    assert r.ok and "4 slides" in r.output
    z = _parts_are_well_formed(ctx.workspace.root / "deck.pptx")
    assert len([n for n in z.namelist() if n.startswith("ppt/slides/slide")]) == 4
    assert "a:tbl" in z.read("ppt/slides/slide3.xml").decode()
    assert 'rtl="1"' in z.read("ppt/slides/slide4.xml").decode()
    text = tools["read_file"].run({"path": "deck.pptx"}).output
    assert "Agenda" in text and "formulas" in text and "Documents for everyone" in text and "إطلاق التطبيق" in text


def test_create_document_errors(cfg, monkeypatch):
    ctx, tools = _tools(cfg)
    run = tools["create_document"].run
    assert "use .docx" in run({"path": "notes.txt", "content": "hi"}).output
    assert "only for .xlsx" in run({"path": "a.docx", "content": "x", "sheets": {"s": [[1]]}}).output
    assert "needs data" in run({"path": "a.xlsx", "content": "no tables here"}).output
    assert "empty" in run({"path": "a.docx", "content": ""}).output
    monkeypatch.setattr(dw, "_playwright_ok", lambda: False)
    monkeypatch.setattr(dw, "_soffice", lambda: None)
    r = run({"path": "a.pdf", "content": "# Hi"})
    assert not r.ok and "browser extra" in r.output and not (ctx.workspace.root / "a.pdf").exists()


def test_create_document_stays_in_workspace(cfg):
    ctx, tools = _tools(cfg)
    r = tools["create_document"].run({"path": "../escape.docx", "content": "# x"})
    assert not r.ok and "outside the workspace" in r.output
    assert not (ctx.workspace.root.parent / "escape.docx").exists()


def _chromium_ready() -> bool:
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            pw.chromium.launch(headless=True).close()
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _chromium_ready(), reason="needs Playwright with Chromium")
def test_create_pdf_with_arabic(cfg):
    ctx, tools = _tools(cfg)
    r = tools["create_document"].run({"path": "report.pdf", "content": REPORT, "title": "Q4"})
    assert r.ok, r.output
    text = tools["read_file"].run({"path": "report.pdf"}).output
    assert "Quarterly report" in text and "Riyadh" in text
