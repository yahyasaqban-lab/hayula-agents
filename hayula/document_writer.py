"""Create Word, Excel, PowerPoint and PDF files from Markdown.

Word (.docx), Excel (.xlsx) and PowerPoint (.pptx) files are zipped XML and are
written with the standard library, so they need no extra packages. PDFs are
rendered from HTML with Playwright's Chromium (the `browser` extra), which shapes
Arabic correctly; LibreOffice is used instead when it is installed and
Playwright is not.

Markdown understood: `#` headings, paragraphs, **bold**, *italic*, `code`,
[links](url), `-` bullets and `1.` numbered lists (indent for sub-items), `|`
tables, `>` quotes, fenced code blocks, and a line of `---` for a page break.
Paragraphs whose first letter is Arabic or Hebrew are laid out right-to-left.
"""

from __future__ import annotations

import datetime
import html
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape as _xml_escape

WRITABLE_SUFFIXES = {".docx", ".xlsx", ".pptx", ".pdf"}


class DocumentWriteError(Exception):
    pass


# ---------------------------------------------------------------------------
# Markdown -> blocks
# ---------------------------------------------------------------------------

_RTL = re.compile(r"[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]")
_STRONG_LTR = re.compile(r"[A-Za-z\u00C0-\u024F\u0370-\u03FF\u0400-\u04FF]")
_ILLEGAL_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
_INLINE = re.compile(
    r"(`[^`\n]+`"                      # `code`
    r"|\*\*[^*\n]+\*\*|__[^_\n]+__"    # **bold**
    r"|\*[^*\s][^*\n]*\*"              # *italic*
    r"|(?<!\w)_[^_\s][^_\n]*_(?!\w)"   # _italic_
    r"|\[[^\]\n]+\]\([^)\s]+\))"       # [text](url)
)


def is_rtl(text: str) -> bool:
    """True when the first strong letter is Arabic or Hebrew."""
    for ch in text:
        if _RTL.match(ch):
            return True
        if _STRONG_LTR.match(ch):
            return False
    return False


def _x(text: str) -> str:
    return _xml_escape(_ILLEGAL_XML.sub("", str(text)), {'"': "&quot;"})


def inline_runs(text: str) -> list[tuple[str, str]]:
    """Split inline Markdown into (text, style) runs; style is '', 'b', 'i', 'code' or 'link:<url>'."""
    runs: list[tuple[str, str]] = []
    pos = 0
    for m in _INLINE.finditer(text):
        if m.start() > pos:
            runs.append((text[pos:m.start()], ""))
        tok = m.group(0)
        if tok.startswith("`"):
            runs.append((tok[1:-1], "code"))
        elif tok.startswith(("**", "__")):
            runs.append((tok[2:-2], "b"))
        elif tok.startswith("["):
            label, url = re.match(r"\[([^\]]+)\]\(([^)]+)\)", tok).groups()
            runs.append((label, "link:" + url))
        else:
            runs.append((tok[1:-1], "i"))
        pos = m.end()
    if pos < len(text):
        runs.append((text[pos:], ""))
    return [r for r in runs if r[0]]


def plain(text: str) -> str:
    return "".join(t for t, _ in inline_runs(text))


def _split_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", s)]


def _level(indent: str) -> int:
    return min(len(indent.replace("\t", "    ")) // 2, 2)


def parse_markdown(md: str) -> list[tuple]:
    """Blocks: (heading, level, text) (para, text) (bullet, level, text) (number, level, text, list_id)
    (table, rows) (quote, text) (code, text) (break,)."""
    blocks: list[tuple] = []
    lines = str(md).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    para: list[str] = []
    list_id = 0
    open_lists: dict[int, int] = {}  # indent level -> id of the numbered list open there
    i = 0

    def flush():
        if para:
            blocks.append(("para", " ".join(s.strip() for s in para)))
            para.clear()

    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if s.startswith("```"):
            flush()
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            blocks.append(("code", "\n".join(code)))
            continue
        if not s:
            flush()
            i += 1
            continue
        m = re.match(r"(#{1,6})\s+(.*)", s)
        if m:
            flush()
            blocks.append(("heading", len(m.group(1)), m.group(2).strip().rstrip("#").strip()))
            i += 1
            continue
        if re.fullmatch(r"(-\s*){3,}|(\*\s*){3,}|(_\s*){3,}", s):
            flush()
            blocks.append(("break",))
            i += 1
            continue
        if s.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = _split_row(lines[i])
                if not all(re.fullmatch(r":?-{1,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            width = max((len(r) for r in rows), default=0)
            blocks.append(("table", [r + [""] * (width - len(r)) for r in rows]))
            continue
        m = re.match(r"(\s*)[-*+•]\s+(.*)", line)
        if m:
            flush()
            level = _level(m.group(1))
            for k in [k for k in open_lists if k >= level]:
                del open_lists[k]  # a bullet at this level ends a numbered list here
            blocks.append(("bullet", level, m.group(2).strip()))
            i += 1
            continue
        m = re.match(r"(\s*)\d+[.)]\s+(.*)", line)
        if m:
            flush()
            level = _level(m.group(1))
            if not blocks or blocks[-1][0] not in ("number", "bullet"):
                open_lists.clear()
            for k in [k for k in open_lists if k > level]:
                del open_lists[k]
            if level not in open_lists:
                list_id += 1
                open_lists[level] = list_id
            blocks.append(("number", level, m.group(2).strip(), open_lists[level]))
            i += 1
            continue
        if s.startswith(">"):
            flush()
            blocks.append(("quote", s.lstrip(">").strip()))
            i += 1
            continue
        para.append(line)
        i += 1
    flush()
    return blocks


# ---------------------------------------------------------------------------
# Zip helper
# ---------------------------------------------------------------------------

XML_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS_S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
CT = "application/vnd.openxmlformats-officedocument"


def _rels(items: list[tuple[str, str, str]]) -> str:
    body = "".join(f'<Relationship Id="{i}" Type="{t}" Target="{_x(tg)}"/>' for i, t, tg in items)
    return f'{XML_HEAD}<Relationships xmlns="{NS_REL}">{body}</Relationships>'


def _content_types(overrides: list[tuple[str, str]], defaults: list[tuple[str, str]] | None = None) -> str:
    d = [("rels", "application/vnd.openxmlformats-package.relationships+xml"), ("xml", "application/xml")]
    d += defaults or []
    body = "".join(f'<Default Extension="{e}" ContentType="{c}"/>' for e, c in d)
    body += "".join(f'<Override PartName="{p}" ContentType="{c}"/>' for p, c in overrides)
    return f'{XML_HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">{body}</Types>'


def _doc_props(title: str) -> dict[str, str]:
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    core = (f'{XML_HEAD}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{_x(title)}</dc:title><dc:creator>Hayula Agents</dc:creator>'
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
            f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified></cp:coreProperties>')
    app = (f'{XML_HEAD}<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
           '<Application>Hayula Agents</Application></Properties>')
    return {"docProps/core.xml": core, "docProps/app.xml": app}


_PKG_RELS = [
    ("rId2", "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties", "docProps/core.xml"),
    ("rId3", f"{NS_R}/extended-properties", "docProps/app.xml"),
]
_PROPS_CT = [("/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
             ("/docProps/app.xml", f"{CT}.extended-properties+xml")]


def _write_zip(path: Path, parts: dict[str, str]):
    tmp = path.with_name(f".{path.name}.tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", parts.pop("[Content_Types].xml"))  # must come first
        for name, data in parts.items():
            z.writestr(name, data)
    tmp.replace(path)


# ---------------------------------------------------------------------------
# Word
# ---------------------------------------------------------------------------

_DOCX_WIDTH = 9026  # A4 width minus 2.54 cm margins, in twentieths of a point


def _w_runs(text: str, rtl: bool, base: str = "", links: list | None = None) -> str:
    out = []
    for t, style in inline_runs(text):
        props = []
        if "b" in (style, base):
            props += ["<w:b/>", "<w:bCs/>"]
        if "i" in (style, base):
            props += ["<w:i/>", "<w:iCs/>"]
        if style == "code" or base == "code":
            props.append('<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/><w:shd w:val="clear" w:color="auto" w:fill="F2F2F2"/>')
        if style.startswith("link:"):
            props.append('<w:color w:val="0563C1"/><w:u w:val="single"/>')
        if rtl or _RTL.search(t):
            props.append("<w:rtl/>")
        rpr = f"<w:rPr>{''.join(props)}</w:rPr>" if props else ""
        run = f'<w:r>{rpr}<w:t xml:space="preserve">{_x(t)}</w:t></w:r>'
        if style.startswith("link:") and links is not None:
            links.append(style[5:])
            run = f'<w:hyperlink r:id="rIdLink{len(links)}">{run}</w:hyperlink>'
        out.append(run)
    return "".join(out)


def _w_para(text: str, style: str | None = None, num: tuple[int, int] | None = None,
            base: str = "", links: list | None = None, rtl: bool | None = None) -> str:
    rtl = is_rtl(plain(text)) if rtl is None else rtl
    ppr = []
    if style:
        ppr.append(f'<w:pStyle w:val="{style}"/>')
    if num:
        ppr.append(f'<w:numPr><w:ilvl w:val="{num[0]}"/><w:numId w:val="{num[1]}"/></w:numPr>')
    if rtl:
        ppr.append("<w:bidi/>")
    pp = f"<w:pPr>{''.join(ppr)}</w:pPr>" if ppr else ""
    return f"<w:p>{pp}{_w_runs(text, rtl, base, links)}</w:p>"


def _w_table(rows: list[list[str]], links: list) -> str:
    n = max(len(r) for r in rows)
    col = _DOCX_WIDTH // n
    rtl = sum(is_rtl(plain(c)) for r in rows for c in r) > sum(1 for r in rows for c in r if c.strip()) / 2
    grid = "".join(f'<w:gridCol w:w="{col}"/>' for _ in range(n))
    body = []
    for ri, r in enumerate(rows):
        head = ri == 0 and len(rows) > 1
        cells = []
        for c in r:
            shd = '<w:shd w:val="clear" w:color="auto" w:fill="D9E2F3"/>' if head else ""
            cells.append(f'<w:tc><w:tcPr><w:tcW w:w="{5000 // n}" w:type="pct"/>{shd}</w:tcPr>'
                         f'{_w_para(c, "TableText", base="b" if head else "", links=links)}</w:tc>')
        trpr = "<w:trPr><w:tblHeader/></w:trPr>" if head else ""
        body.append(f"<w:tr>{trpr}{''.join(cells)}</w:tr>")
    bidi = "<w:bidiVisual/>" if rtl else ""
    edge = 'w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"'
    borders = "".join(f"<w:{side} {edge}/>" for side in ("top", "left", "bottom", "right", "insideH", "insideV"))
    return (f'<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/>{bidi}<w:tblW w:w="5000" w:type="pct"/>'
            f'<w:tblBorders>{borders}</w:tblBorders><w:tblLayout w:type="fixed"/>'
            f'<w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" w:noHBand="0" w:noVBand="1"/>'
            f"</w:tblPr><w:tblGrid>{grid}</w:tblGrid>{''.join(body)}</w:tbl>")


_DOCX_STYLES = f"""{XML_HEAD}<w:styles xmlns:w="{NS_W}">
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Calibri" w:cs="Arial"/>
<w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="en-US" w:bidi="ar-SA"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>
<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/>
<w:pPr><w:spacing w:after="240"/></w:pPr><w:rPr><w:b/><w:bCs/><w:color w:val="1F3864"/><w:sz w:val="48"/><w:szCs w:val="48"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/>
<w:pPr><w:keepNext/><w:spacing w:before="360" w:after="120"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:bCs/><w:color w:val="1F3864"/><w:sz w:val="32"/><w:szCs w:val="32"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/>
<w:pPr><w:keepNext/><w:spacing w:before="240" w:after="80"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:bCs/><w:color w:val="2F5496"/><w:sz w:val="26"/><w:szCs w:val="26"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="heading 3"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/>
<w:pPr><w:keepNext/><w:spacing w:before="200" w:after="60"/><w:outlineLvl w:val="2"/></w:pPr><w:rPr><w:b/><w:bCs/><w:color w:val="2F5496"/><w:sz w:val="24"/><w:szCs w:val="24"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/><w:basedOn w:val="Normal"/><w:qFormat/><w:pPr><w:spacing w:after="60"/><w:contextualSpacing/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="Quote"><w:name w:val="Quote"/><w:basedOn w:val="Normal"/><w:qFormat/>
<w:pPr><w:ind w:left="567" w:right="567"/></w:pPr><w:rPr><w:i/><w:iCs/><w:color w:val="595959"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Code"><w:name w:val="Code"/><w:basedOn w:val="Normal"/>
<w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/><w:shd w:val="clear" w:color="auto" w:fill="F2F2F2"/></w:pPr>
<w:rPr><w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/><w:sz w:val="19"/><w:szCs w:val="19"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="TableText"><w:name w:val="Table Text"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:before="40" w:after="40"/></w:pPr></w:style>
<w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/><w:tblPr><w:tblInd w:w="0" w:type="dxa"/>
<w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="108" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>
<w:style w:type="table" w:styleId="TableGrid"><w:name w:val="Table Grid"/><w:basedOn w:val="TableNormal"/><w:tblPr><w:tblBorders>
<w:top w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/><w:left w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>
<w:bottom w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/><w:right w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>
<w:insideH w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/><w:insideV w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>
</w:tblBorders></w:tblPr></w:style>
</w:styles>"""


def _docx_numbering(numbered_lists: list[int]) -> str:
    def lvls(kind: str) -> str:
        out = []
        for lvl in range(3):
            fmt, text = (("bullet", "•◦▪"[lvl]) if kind == "bullet"
                         else ("decimal" if lvl == 0 else "lowerLetter" if lvl == 1 else "lowerRoman", f"%{lvl + 1}."))
            out.append(f'<w:lvl w:ilvl="{lvl}"><w:start w:val="1"/><w:numFmt w:val="{fmt}"/><w:lvlText w:val="{text}"/>'
                       f'<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="{720 * (lvl + 1)}" w:hanging="360"/></w:pPr></w:lvl>')
        return "".join(out)

    nums = '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
    for lid in numbered_lists:
        nums += (f'<w:num w:numId="{lid + 1}"><w:abstractNumId w:val="1"/>'
                 '<w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride></w:num>')
    return (f'{XML_HEAD}<w:numbering xmlns:w="{NS_W}">'
            f'<w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/>{lvls("bullet")}</w:abstractNum>'
            f'<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="hybridMultilevel"/>{lvls("number")}</w:abstractNum>'
            f"{nums}</w:numbering>")


def write_docx(path: Path, blocks: list[tuple], title: str = "") -> str:
    body: list[str] = []
    links: list[str] = []
    numbered: list[int] = []
    counts = {"heading": 0, "table": 0}
    if title:
        body.append(_w_para(title, "Title"))
    for b in blocks:
        kind = b[0]
        if kind == "heading":
            counts["heading"] += 1
            body.append(_w_para(b[2], f"Heading{min(b[1], 3)}", links=links))
        elif kind == "para":
            body.append(_w_para(b[1], links=links))
        elif kind == "bullet":
            body.append(_w_para(b[2], "ListParagraph", (b[1], 1), links=links))
        elif kind == "number":
            if b[3] not in numbered:
                numbered.append(b[3])
            body.append(_w_para(b[2], "ListParagraph", (b[1], b[3] + 1), links=links))
        elif kind == "quote":
            body.append(_w_para(b[1], "Quote", links=links))
        elif kind == "code":
            for line in (b[1].split("\n") or [""]):
                body.append(f'<w:p><w:pPr><w:pStyle w:val="Code"/></w:pPr><w:r><w:t xml:space="preserve">{_x(line)}</w:t></w:r></w:p>')
        elif kind == "table" and b[1]:
            counts["table"] += 1
            body.append(_w_table(b[1], links))
            body.append("<w:p/>")
        elif kind == "break":
            body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
    sect = ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>')
    document = (f'{XML_HEAD}<w:document xmlns:w="{NS_W}" xmlns:r="{NS_R}"><w:body>{"".join(body)}{sect}</w:body></w:document>')
    doc_rels = [("rIdStyles", f"{NS_R}/styles", "styles.xml"), ("rIdNumbering", f"{NS_R}/numbering", "numbering.xml")]
    rels_xml = _rels(doc_rels)
    if links:
        extra = "".join(f'<Relationship Id="rIdLink{i}" Type="{NS_R}/hyperlink" Target="{_x(u)}" TargetMode="External"/>'
                        for i, u in enumerate(links, 1))
        rels_xml = rels_xml.replace("</Relationships>", extra + "</Relationships>")
    parts = {
        "[Content_Types].xml": _content_types([
            ("/word/document.xml", f"{CT}.wordprocessingml.document.main+xml"),
            ("/word/styles.xml", f"{CT}.wordprocessingml.styles+xml"),
            ("/word/numbering.xml", f"{CT}.wordprocessingml.numbering+xml"),
        ] + _PROPS_CT),
        "_rels/.rels": _rels([("rId1", f"{NS_R}/officeDocument", "word/document.xml")] + _PKG_RELS),
        "word/document.xml": document,
        "word/_rels/document.xml.rels": rels_xml,
        "word/styles.xml": _DOCX_STYLES,
        "word/numbering.xml": _docx_numbering(numbered),
        **_doc_props(title or _first_heading(blocks)),
    }
    _write_zip(path, parts)
    bits = [f"{counts['heading']} headings" if counts["heading"] else "", f"{counts['table']} tables" if counts["table"] else ""]
    return ", ".join(b for b in bits if b)


def _first_heading(blocks: list[tuple]) -> str:
    return next((plain(b[2]) for b in blocks if b[0] == "heading"), "")


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_NUMBER = re.compile(r"-?(0|[1-9]\d*)(\.\d+)?([eE][-+]?\d+)?")


def _col_name(i: int) -> str:
    name = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        name = chr(65 + r) + name
    return name


def _sheet_name(name: str, used: set[str]) -> str:
    base = re.sub(r"[\[\]:*?/\\]", " ", plain(str(name))).strip().strip("'")[:31] or "Sheet"
    out, n = base, 2
    while out.lower() in used:
        suffix = f" ({n})"
        out = base[:31 - len(suffix)] + suffix
        n += 1
    used.add(out.lower())
    return out


def _xlsx_cell(ref: str, value, header: bool) -> str:
    style = ' s="1"' if header else ""
    if value is None or value == "":
        return f'<c r="{ref}"{style}/>' if header else ""
    if isinstance(value, bool):
        return f'<c r="{ref}" t="b"{style}><v>{int(value)}</v></c>'
    if isinstance(value, (int, float)):
        return f'<c r="{ref}"{style}><v>{value!r}</v></c>'
    text = str(value)
    if not header:
        if text.startswith("=") and len(text) > 1:
            return f'<c r="{ref}"><f>{_x(text[1:])}</f></c>'
        if _NUMBER.fullmatch(text.strip()):
            return f'<c r="{ref}"><v>{text.strip()}</v></c>'
        if _ISO_DATE.fullmatch(text.strip()):
            try:
                d = datetime.date.fromisoformat(text.strip())
                return f'<c r="{ref}" s="2"><v>{(d - datetime.date(1899, 12, 30)).days}</v></c>'
            except ValueError:
                pass
    return f'<c r="{ref}" t="inlineStr"{style}><is><t xml:space="preserve">{_x(text)}</t></is></c>'


def _xlsx_sheet(rows: list[list]) -> str:
    texts = [str(v) for r in rows for v in r if isinstance(v, str) and v]
    rtl = bool(texts) and sum(is_rtl(t) for t in texts) > len(texts) / 2
    ncols = max((len(r) for r in rows), default=0)
    widths = []
    for c in range(ncols):
        longest = max((len(str(r[c])) for r in rows if c < len(r) and r[c] is not None), default=0)
        widths.append(min(max(longest + 2, 8), 60))
    cols = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths))
    data = []
    for ri, r in enumerate(rows):
        header = ri == 0 and len(rows) > 1
        cells = "".join(_xlsx_cell(f"{_col_name(ci)}{ri + 1}", v, header) for ci, v in enumerate(r))
        data.append(f'<row r="{ri + 1}">{cells}</row>')
    view = ' rightToLeft="1"' if rtl else ""
    pane = ('<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
            '<selection pane="bottomLeft" activeCell="A2" sqref="A2"/>') if len(rows) > 1 else ""
    return (f'{XML_HEAD}<worksheet xmlns="{NS_S}" xmlns:r="{NS_R}">'
            f'<sheetViews><sheetView workbookViewId="0"{view}>{pane}</sheetView></sheetViews>'
            '<sheetFormatPr defaultRowHeight="15"/>'
            + (f"<cols>{cols}</cols>" if cols else "")
            + f"<sheetData>{''.join(data)}</sheetData></worksheet>")


_XLSX_STYLES = f"""{XML_HEAD}<styleSheet xmlns="{NS_S}">
<numFmts count="1"><numFmt numFmtId="164" formatCode="yyyy-mm-dd"/></numFmts>
<fonts count="2"><font><sz val="11"/><name val="Calibri"/><family val="2"/></font><font><b/><sz val="11"/><name val="Calibri"/><family val="2"/></font></fonts>
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFD9E2F3"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>
<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""


def write_xlsx(path: Path, sheets: dict[str, list[list]], title: str = "") -> str:
    if not sheets:
        raise DocumentWriteError("An Excel file needs data: give `sheets` ({name: rows}) or a Markdown table in `content`.")
    used: set[str] = set()
    names, xml_sheets = [], []
    for name, rows in sheets.items():
        if not isinstance(rows, list) or not all(isinstance(r, list) for r in rows):
            raise DocumentWriteError(f"Sheet {name!r}: rows must be a list of lists (one list of cells per row).")
        names.append(_sheet_name(name, used))
        xml_sheets.append(_xlsx_sheet(rows))
    sheet_tags = "".join(f'<sheet name="{_x(n)}" sheetId="{i}" r:id="rId{i}"/>' for i, n in enumerate(names, 1))
    workbook = (f'{XML_HEAD}<workbook xmlns="{NS_S}" xmlns:r="{NS_R}"><bookViews><workbookView/></bookViews>'
                f'<sheets>{sheet_tags}</sheets><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>')
    n = len(names)
    wb_rels = [(f"rId{i}", f"{NS_R}/worksheet", f"worksheets/sheet{i}.xml") for i in range(1, n + 1)]
    wb_rels.append((f"rId{n + 1}", f"{NS_R}/styles", "styles.xml"))
    parts = {
        "[Content_Types].xml": _content_types(
            [("/xl/workbook.xml", f"{CT}.spreadsheetml.sheet.main+xml"), ("/xl/styles.xml", f"{CT}.spreadsheetml.styles+xml")]
            + [(f"/xl/worksheets/sheet{i}.xml", f"{CT}.spreadsheetml.worksheet+xml") for i in range(1, n + 1)]
            + _PROPS_CT),
        "_rels/.rels": _rels([("rId1", f"{NS_R}/officeDocument", "xl/workbook.xml")] + _PKG_RELS),
        "xl/workbook.xml": workbook,
        "xl/_rels/workbook.xml.rels": _rels(wb_rels),
        "xl/styles.xml": _XLSX_STYLES,
        **{f"xl/worksheets/sheet{i}.xml": x for i, x in enumerate(xml_sheets, 1)},
        **_doc_props(title),
    }
    _write_zip(path, parts)
    return ", ".join(f"{nm} ({len(rows)} rows)" for nm, rows in zip(names, sheets.values(), strict=True))


def sheets_from_blocks(blocks: list[tuple]) -> dict[str, list[list]]:
    """Each Markdown table becomes a sheet, named after the heading above it."""
    sheets: dict[str, list[list]] = {}
    heading = ""
    for b in blocks:
        if b[0] == "heading":
            heading = plain(b[2])
        elif b[0] == "table" and b[1]:
            name = heading or f"Sheet{len(sheets) + 1}"
            while name in sheets:
                name += " "
            sheets[name] = [[plain(c) for c in r] for r in b[1]]
            heading = ""
    return sheets


# ---------------------------------------------------------------------------
# PowerPoint
# ---------------------------------------------------------------------------

EMU = 914400  # per inch
SLIDE_W, SLIDE_H = 12192000, 6858000  # 16:9
_MARGIN = 609600
_NSP = f'xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"'
_GRP = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')


def _a_runs(text: str, size: int, color: str = "262626", bold: bool = False) -> str:
    out = []
    for t, style in inline_runs(text):
        b = ' b="1"' if bold or style == "b" else ""
        i = ' i="1"' if style == "i" else ""
        lang = "ar-SA" if _RTL.search(t) else "en-US"
        font = '<a:latin typeface="Consolas"/><a:cs typeface="Consolas"/>' if style == "code" else '<a:latin typeface="Calibri"/><a:cs typeface="Arial"/>'
        col = "0563C1" if style.startswith("link:") else color
        u = ' u="sng"' if style.startswith("link:") else ""
        out.append(f'<a:r><a:rPr lang="{lang}" sz="{size}"{b}{i}{u} dirty="0"><a:solidFill><a:srgbClr val="{col}"/></a:solidFill>'
                   f"{font}</a:rPr><a:t>{_x(t)}</a:t></a:r>")
    return "".join(out) or f'<a:endParaRPr lang="en-US" sz="{size}" dirty="0"/>'


def _a_para(text: str, size: int, bullet: int | None = None, number: int | None = None,
            color: str = "262626", bold: bool = False, align: str | None = None) -> str:
    rtl = is_rtl(plain(text))
    attrs = ' rtl="1"' if rtl else ""
    algn = align or ("r" if rtl else "l")
    if bullet is not None or number is not None:
        lvl = bullet if bullet is not None else number
        mar = 342900 + lvl * 342900
        mark = ('<a:buFont typeface="Arial"/><a:buChar char="' + "•–▪"[lvl] + '"/>' if bullet is not None
                else '<a:buFont typeface="+mj-lt"/><a:buAutoNum type="arabicPeriod"/>')
        ppr = f'<a:pPr marL="{mar}" lvl="{lvl}" indent="-342900" algn="{algn}"{attrs}><a:spcBef><a:spcPts val="600"/></a:spcBef>{mark}</a:pPr>'
    else:
        ppr = f'<a:pPr marL="0" indent="0" algn="{algn}"{attrs}><a:spcBef><a:spcPts val="600"/></a:spcBef><a:buNone/></a:pPr>'
    return f"<a:p>{ppr}{_a_runs(text, size, color, bold)}</a:p>"


def _textbox(sid: int, name: str, x: int, y: int, w: int, h: int, paras: str, anchor: str = "t") -> str:
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{_x(name)}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square" lIns="91440" tIns="45720" rIns="91440" bIns="45720" anchor="{anchor}">'
            f"<a:normAutofit/></a:bodyPr><a:lstStyle/>{paras}</p:txBody></p:sp>")


def _a_table(sid: int, rows: list[list[str]], x: int, y: int, w: int, h: int) -> str:
    n = max(len(r) for r in rows)
    col = w // n
    size = 1400 if len(rows) <= 8 else 1100
    row_h = max(min(h // max(len(rows), 1), 457200), 274320)
    line = '<a:{0} w="12700"><a:solidFill><a:srgbClr val="BFBFBF"/></a:solidFill></a:{0}>'
    borders = "".join(line.format(s) for s in ("lnL", "lnR", "lnT", "lnB"))
    trs = []
    for ri, r in enumerate(rows):
        head = ri == 0 and len(rows) > 1
        fill = "D9E2F3" if head else ("F7F9FC" if ri % 2 == 0 else "FFFFFF")
        tcs = "".join(
            f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/>{_a_para(c, size, bold=head)}</a:txBody>'
            f'<a:tcPr marL="91440" marR="91440" marT="45720" marB="45720">{borders}<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill></a:tcPr></a:tc>'
            for c in r)
        trs.append(f'<a:tr h="{row_h}">{tcs}</a:tr>')
    grid = "".join(f'<a:gridCol w="{col}"/>' for _ in range(n))
    return (f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{sid}" name="Table {sid}"/>'
            '<p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
            f'<p:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{col * n}" cy="{row_h * len(rows)}"/></p:xfrm>'
            '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
            f'<a:tbl><a:tblPr firstRow="1" bandRow="1"/><a:tblGrid>{grid}</a:tblGrid>{"".join(trs)}</a:tbl>'
            "</a:graphicData></a:graphic></p:graphicFrame>")


def slides_from_blocks(blocks: list[tuple], title: str = "") -> list[dict]:
    """Each level-1 heading starts a slide; a level-2 heading right after it is the subtitle."""
    slides: list[dict] = []
    cur: dict | None = None
    for b in blocks:
        if b[0] == "heading" and (b[1] == 1 or cur is None):
            cur = {"title": b[2], "subtitle": "", "items": [], "tables": []}
            slides.append(cur)
            continue
        if cur is None:
            cur = {"title": title, "subtitle": "", "items": [], "tables": []}
            slides.append(cur)
        if b[0] == "heading":
            if not cur["items"] and not cur["tables"] and not cur["subtitle"]:
                cur["subtitle"] = b[2]
            else:
                cur["items"].append(("text", b[2], True))
        elif b[0] == "table" and b[1]:
            cur["tables"].append(b[1])
        elif b[0] == "bullet":
            cur["items"].append(("bullet", b[2], b[1]))
        elif b[0] == "number":
            cur["items"].append(("number", b[2], b[1]))
        elif b[0] in ("para", "quote"):
            cur["items"].append(("text", b[1], False))
        elif b[0] == "code":
            for line in b[1].split("\n"):
                cur["items"].append(("text", f"`{line}`" if line.strip() else "", False))
    if title and slides and slides[0]["title"] != title:
        slides.insert(0, {"title": title, "subtitle": "", "items": [], "tables": []})
    return slides


def _slide_xml(slide: dict, index: int) -> str:
    shapes = []
    items, tables = slide["items"], slide["tables"]
    title, subtitle = slide["title"], slide["subtitle"]
    is_cover = not tables and len(items) <= 2 and all(k == "text" for k, *_ in items) and (index == 0 or not items)
    width = SLIDE_W - 2 * _MARGIN
    if is_cover:
        paras = _a_para(title, 4400, color="1F3864", bold=True, align="ctr")
        shapes.append(_textbox(2, "Title", _MARGIN, 2057400, width, 1371600, paras, anchor="b"))
        sub = [subtitle] + [t for _, t, *_ in items] if subtitle else [t for _, t, *_ in items]
        if sub:
            sp = "".join(_a_para(s, 2400, color="595959", align="ctr") for s in sub if s)
            shapes.append(_textbox(3, "Subtitle", _MARGIN, 3566160, width, 1371600, sp))
    else:
        shapes.append(_textbox(2, "Title", _MARGIN, 342900, width, 914400,
                               _a_para(title, 3200, color="1F3864", bold=True), anchor="b"))
        top = 1371600
        if subtitle:
            shapes.append(_textbox(3, "Subtitle", _MARGIN, 1234440, width, 457200, _a_para(subtitle, 2000, color="595959")))
            top = 1737360
        bottom = SLIDE_H - 457200
        body_h = bottom - top
        sid = 4
        if items:
            size = 2400 if len(items) <= 6 else 2000 if len(items) <= 9 else 1600
            text_h = body_h if not tables else body_h // 3
            paras = []
            for kind, text, extra in items:
                if kind == "bullet":
                    paras.append(_a_para(text, size - 200 * extra, bullet=extra))
                elif kind == "number":
                    paras.append(_a_para(text, size - 200 * extra, number=extra))
                else:
                    paras.append(_a_para(text, size, bold=bool(extra)))
            shapes.append(_textbox(sid, "Text", _MARGIN, top, width, text_h, "".join(paras)))
            sid += 1
            top += text_h
            body_h = bottom - top
        for t in tables:
            h = body_h // len(tables)
            shapes.append(_a_table(sid, t, _MARGIN, top, width, h))
            sid += 1
            top += h
    return (f'{XML_HEAD}<p:sld {_NSP}><p:cSld><p:spTree>{_GRP}{"".join(shapes)}</p:spTree></p:cSld>'
            "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>")


_THEME = f"""{XML_HEAD}<a:theme xmlns:a="{NS_A}" name="Hayula"><a:themeElements>
<a:clrScheme name="Hayula"><a:dk1><a:srgbClr val="000000"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
<a:dk2><a:srgbClr val="1F3864"/></a:dk2><a:lt2><a:srgbClr val="E7E6E6"/></a:lt2>
<a:accent1><a:srgbClr val="2F5496"/></a:accent1><a:accent2><a:srgbClr val="C55A11"/></a:accent2>
<a:accent3><a:srgbClr val="548235"/></a:accent3><a:accent4><a:srgbClr val="BF8F00"/></a:accent4>
<a:accent5><a:srgbClr val="7030A0"/></a:accent5><a:accent6><a:srgbClr val="2E75B6"/></a:accent6>
<a:hlink><a:srgbClr val="0563C1"/></a:hlink><a:folHlink><a:srgbClr val="954F72"/></a:folHlink></a:clrScheme>
<a:fontScheme name="Hayula"><a:majorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface="Arial"/></a:majorFont>
<a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface="Arial"/></a:minorFont></a:fontScheme>
<a:fmtScheme name="Hayula"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>
<a:lnStyleLst><a:ln w="6350"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="12700"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="19050"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>
<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>
<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>
</a:fmtScheme></a:themeElements><a:objectDefaults/><a:extraClrSchemeLst/></a:theme>"""

_MASTER = (f'{XML_HEAD}<p:sldMaster {_NSP}><p:cSld><p:bg><p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg>'
           f"<p:spTree>{_GRP}</p:spTree></p:cSld>"
           '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" '
           'accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
           '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
           '<p:txStyles><p:titleStyle><a:lvl1pPr><a:defRPr sz="4400"/></a:lvl1pPr></p:titleStyle>'
           '<p:bodyStyle><a:lvl1pPr><a:defRPr sz="2400"/></a:lvl1pPr></p:bodyStyle>'
           '<p:otherStyle><a:lvl1pPr><a:defRPr sz="1800"/></a:lvl1pPr></p:otherStyle></p:txStyles></p:sldMaster>')

_LAYOUT = (f'{XML_HEAD}<p:sldLayout {_NSP} type="blank" preserve="1"><p:cSld name="Blank"><p:spTree>{_GRP}</p:spTree></p:cSld>'
           "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>")


def write_pptx(path: Path, blocks: list[tuple], title: str = "") -> str:
    slides = slides_from_blocks(blocks, title)
    if not slides:
        raise DocumentWriteError("A presentation needs content: start each slide with a '# Title' line.")
    n = len(slides)
    pres_rels = [("rId1", f"{NS_R}/slideMaster", "slideMasters/slideMaster1.xml"), ("rId2", f"{NS_R}/theme", "theme/theme1.xml"),
                 ("rId3", f"{NS_R}/presProps", "presProps.xml"), ("rId4", f"{NS_R}/viewProps", "viewProps.xml"),
                 ("rId5", f"{NS_R}/tableStyles", "tableStyles.xml")]
    pres_rels += [(f"rId{10 + i}", f"{NS_R}/slide", f"slides/slide{i}.xml") for i in range(1, n + 1)]
    sld_ids = "".join(f'<p:sldId id="{255 + i}" r:id="rId{10 + i}"/>' for i in range(1, n + 1))
    presentation = (f'{XML_HEAD}<p:presentation {_NSP} saveSubsetFonts="1">'
                    '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
                    f'<p:sldIdLst>{sld_ids}</p:sldIdLst><p:sldSz cx="{SLIDE_W}" cy="{SLIDE_H}"/>'
                    '<p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    layout_rel = _rels([("rId1", f"{NS_R}/slideLayout", "../slideLayouts/slideLayout1.xml")])
    parts = {
        "[Content_Types].xml": _content_types(
            [("/ppt/presentation.xml", f"{CT}.presentationml.presentation.main+xml"),
             ("/ppt/slideMasters/slideMaster1.xml", f"{CT}.presentationml.slideMaster+xml"),
             ("/ppt/slideLayouts/slideLayout1.xml", f"{CT}.presentationml.slideLayout+xml"),
             ("/ppt/theme/theme1.xml", f"{CT}.theme+xml"),
             ("/ppt/presProps.xml", f"{CT}.presentationml.presProps+xml"),
             ("/ppt/viewProps.xml", f"{CT}.presentationml.viewProps+xml"),
             ("/ppt/tableStyles.xml", f"{CT}.presentationml.tableStyles+xml")]
            + [(f"/ppt/slides/slide{i}.xml", f"{CT}.presentationml.slide+xml") for i in range(1, n + 1)]
            + _PROPS_CT),
        "_rels/.rels": _rels([("rId1", f"{NS_R}/officeDocument", "ppt/presentation.xml")] + _PKG_RELS),
        "ppt/presentation.xml": presentation,
        "ppt/_rels/presentation.xml.rels": _rels(pres_rels),
        "ppt/slideMasters/slideMaster1.xml": _MASTER,
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": _rels([
            ("rId1", f"{NS_R}/slideLayout", "../slideLayouts/slideLayout1.xml"), ("rId2", f"{NS_R}/theme", "../theme/theme1.xml")]),
        "ppt/slideLayouts/slideLayout1.xml": _LAYOUT,
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": _rels([("rId1", f"{NS_R}/slideMaster", "../slideMasters/slideMaster1.xml")]),
        "ppt/theme/theme1.xml": _THEME,
        "ppt/presProps.xml": f"{XML_HEAD}<p:presentationPr {_NSP}/>",
        "ppt/viewProps.xml": (f'{XML_HEAD}<p:viewPr {_NSP}><p:normalViewPr><p:restoredLeft sz="15620"/>'
                              '<p:restoredTop sz="94660"/></p:normalViewPr><p:gridSpacing cx="76200" cy="76200"/></p:viewPr>'),
        "ppt/tableStyles.xml": f'{XML_HEAD}<a:tblStyleLst xmlns:a="{NS_A}" def="{{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}}"/>',
        **{f"ppt/slides/slide{i}.xml": _slide_xml(s, i - 1) for i, s in enumerate(slides, 1)},
        **{f"ppt/slides/_rels/slide{i}.xml.rels": layout_rel for i in range(1, n + 1)},
        **_doc_props(title or plain(slides[0]["title"])),
    }
    _write_zip(path, parts)
    return f"{n} slides"


# ---------------------------------------------------------------------------
# PDF (via HTML)
# ---------------------------------------------------------------------------


def _h_inline(text: str) -> str:
    out = []
    for t, style in inline_runs(text):
        e = html.escape(t)
        if style == "b":
            e = f"<strong>{e}</strong>"
        elif style == "i":
            e = f"<em>{e}</em>"
        elif style == "code":
            e = f"<code>{e}</code>"
        elif style.startswith("link:"):
            e = f'<a href="{html.escape(style[5:], quote=True)}">{e}</a>'
        out.append(e)
    return "".join(out)


def blocks_to_html(blocks: list[tuple], title: str = "") -> str:
    body: list[str] = []
    stack: list[str] = []  # open list tags

    def close_lists(level: int = -1):
        while len(stack) > level + 1:
            body.append(f"</{stack.pop()}>")

    def d(text: str) -> str:
        return ' dir="rtl"' if is_rtl(plain(text)) else ""

    if title:
        body.append(f'<h1 class="title"{d(title)}>{_h_inline(title)}</h1>')
    for b in blocks:
        kind = b[0]
        if kind in ("bullet", "number"):
            level, tag = b[1], "ul" if kind == "bullet" else "ol"
            close_lists(level)
            while len(stack) <= level:
                stack.append(tag)
                body.append(f"<{tag}{d(b[2])}>")
            if stack[level] != tag:
                close_lists(level - 1)
                stack.append(tag)
                body.append(f"<{tag}{d(b[2])}>")
            body.append(f"<li{d(b[2])}>{_h_inline(b[2])}</li>")
            continue
        close_lists()
        if kind == "heading":
            lvl = min(b[1], 3)
            body.append(f"<h{lvl}{d(b[2])}>{_h_inline(b[2])}</h{lvl}>")
        elif kind == "para":
            body.append(f"<p{d(b[1])}>{_h_inline(b[1])}</p>")
        elif kind == "quote":
            body.append(f"<blockquote{d(b[1])}>{_h_inline(b[1])}</blockquote>")
        elif kind == "code":
            body.append(f"<pre><code>{html.escape(b[1])}</code></pre>")
        elif kind == "table" and b[1]:
            rows = b[1]
            cells = [c for r in rows for c in r if c.strip()]
            rtl = cells and sum(is_rtl(plain(c)) for c in cells) > len(cells) / 2
            t = [f'<table{" dir=rtl" if rtl else ""}>']
            for ri, r in enumerate(rows):
                tag = "th" if ri == 0 and len(rows) > 1 else "td"
                t.append("<tr>" + "".join(f"<{tag}{d(c)}>{_h_inline(c)}</{tag}>" for c in r) + "</tr>")
            t.append("</table>")
            body.append("".join(t))
        elif kind == "break":
            body.append('<div class="page-break"></div>')
    close_lists()
    css = """
@page { size: A4; margin: 2.2cm 2cm; }
body { font-family: Calibri, "Segoe UI", -apple-system, "Helvetica Neue", "Noto Sans", "Noto Naskh Arabic",
       "Geeza Pro", Tahoma, Arial, sans-serif; font-size: 11pt; line-height: 1.45; color: #262626; }
h1, h2, h3 { color: #1F3864; line-height: 1.25; page-break-after: avoid; }
h1 { font-size: 20pt; margin: 0.9em 0 0.3em; } h1.title { font-size: 26pt; margin-top: 0; }
h2 { font-size: 15pt; color: #2F5496; margin: 0.9em 0 0.3em; } h3 { font-size: 12.5pt; color: #2F5496; }
p { margin: 0 0 0.6em; } li { margin: 0.15em 0; }
table { border-collapse: collapse; width: 100%; margin: 0.6em 0 1em; page-break-inside: auto; }
th, td { border: 1px solid #BFBFBF; padding: 4pt 6pt; text-align: start; vertical-align: top; }
th { background: #D9E2F3; } tr { page-break-inside: avoid; }
code { font-family: Consolas, Menlo, monospace; background: #F2F2F2; padding: 0 2pt; font-size: 0.92em; }
pre { background: #F2F2F2; padding: 8pt; white-space: pre-wrap; } pre code { padding: 0; background: none; }
blockquote { margin: 0.6em 1.5em; color: #595959; font-style: italic; }
a { color: #0563C1; } .page-break { page-break-after: always; }
"""
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{html.escape(title or _first_heading(blocks))}</title>'
            f"<style>{css}</style></head><body>{''.join(body)}</body></html>")


def _playwright_ok() -> bool:
    try:
        import playwright.sync_api  # noqa: F401

        return True
    except ImportError:
        return False


def _soffice() -> str | None:
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    mac = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
    return str(mac) if mac.exists() else None


def write_pdf(path: Path, blocks: list[tuple], title: str = "") -> str:
    if _playwright_ok():
        from playwright.sync_api import sync_playwright

        page_html = blocks_to_html(blocks, title)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                try:
                    page = browser.new_page()
                    page.set_content(page_html, wait_until="load")
                    tmp = path.with_name(f".{path.name}.tmp")
                    page.pdf(path=str(tmp), format="A4", print_background=True, prefer_css_page_size=True)
                    tmp.replace(path)
                finally:
                    browser.close()
            return "rendered with Chromium"
        except Exception as e:  # e.g. the browser was never downloaded
            if not _soffice():
                raise DocumentWriteError(f"Could not render the PDF with Playwright ({e}). "
                                         "Run `playwright install chromium` once, then try again.") from None
    office = _soffice()
    if office:
        with tempfile.TemporaryDirectory() as tmpdir:
            src = Path(tmpdir) / (path.stem + ".docx")
            write_docx(src, blocks, title)
            r = subprocess.run([office, "--headless", "--convert-to", "pdf", "--outdir", tmpdir, str(src)],
                               capture_output=True, text=True, timeout=180)
            out = Path(tmpdir) / (path.stem + ".pdf")
            if r.returncode != 0 or not out.exists():
                raise DocumentWriteError(f"LibreOffice could not convert the document: {(r.stderr or r.stdout).strip()[:300]}")
            shutil.move(str(out), path)
        return "converted with LibreOffice"
    raise DocumentWriteError(
        "Creating PDFs needs a renderer: install the browser extra (`pip install \"hayula-agents[browser]\"`, "
        "then `playwright install chromium`) or LibreOffice. Alternatively create a .docx file.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def create_document(path: Path, content: str = "", sheets: dict | None = None, title: str = "") -> str:
    """Write the file and return a short summary of what is in it."""
    suffix = path.suffix.lower()
    if suffix not in WRITABLE_SUFFIXES:
        raise DocumentWriteError(f"Can't create {suffix or 'files without an extension'}: use .docx, .xlsx, .pptx or .pdf "
                                 "(write_file is for text files such as .md, .csv or .html).")
    title = plain(title or "").strip()
    blocks = parse_markdown(content or "")
    if suffix == ".xlsx":
        data = dict(sheets or {})
        for name, rows in sheets_from_blocks(blocks).items():
            data.setdefault(name, rows)
        return write_xlsx(path, data, title)
    if sheets:
        raise DocumentWriteError("`sheets` is only for .xlsx files; use Markdown tables in `content` for other types.")
    if not blocks and not title:
        raise DocumentWriteError("`content` is empty: give the document's text as Markdown.")
    if suffix == ".docx":
        return write_docx(path, blocks, title)
    if suffix == ".pptx":
        return write_pptx(path, blocks, title)
    return write_pdf(path, blocks, title)
