"""Extract readable text from PDF, Word, PowerPoint and Excel files.

Office files (.docx, .pptx, .xlsx) are zipped XML and are read with the standard
library. PDFs use pypdf (pure Python). Output is plain text with light Markdown
(headings, `|`-separated table rows) so a model can follow the structure.
"""

from __future__ import annotations

import datetime
import posixpath
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

DOCUMENT_SUFFIXES = {".pdf", ".docx", ".docm", ".pptx", ".pptm", ".xlsx", ".xlsm"}
LEGACY_SUFFIXES = {".doc", ".ppt", ".xls", ".rtf", ".odt", ".odp", ".ods"}

MAX_XML_BYTES = 64 * 1024 * 1024  # refuse zip members that expand beyond this (zip bombs)
MAX_SHEET_ROWS = 5000

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


class DocumentError(Exception):
    pass


def is_document(path: Path) -> bool:
    return path.suffix.lower() in DOCUMENT_SUFFIXES


def extract_text(path: Path, pages: str | None = None, max_chars: int = 20000) -> str:
    """Return the text of a document. `pages` ("3" or "2-5") applies to PDFs."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _pdf(path, pages, max_chars)
    try:
        with zipfile.ZipFile(path) as z:
            if suffix in (".docx", ".docm"):
                return _docx(z)
            if suffix in (".pptx", ".pptm"):
                return _pptx(z)
            if suffix in (".xlsx", ".xlsm"):
                return _xlsx(z)
    except zipfile.BadZipFile:
        raise DocumentError(f"{path.name} is not a valid {suffix} file (it may be damaged or an older format)") from None
    raise DocumentError(f"Unsupported document type: {suffix}")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _xml(z: zipfile.ZipFile, name: str) -> ET.Element | None:
    try:
        info = z.getinfo(name)
    except KeyError:
        return None
    if info.file_size > MAX_XML_BYTES:
        raise DocumentError(f"{name} inside the file is too large to read ({info.file_size} bytes)")
    return ET.fromstring(z.read(info))


def _rels(z: zipfile.ZipFile, part: str) -> dict[str, str]:
    """Relationship id -> target path (inside the zip) for an OOXML part."""
    folder, name = posixpath.split(part)
    root = _xml(z, posixpath.join(folder, "_rels", name + ".rels"))
    out = {}
    if root is not None:
        for rel in root.iter(REL + "Relationship"):
            target = rel.get("Target", "")
            if rel.get("TargetMode") == "External":
                continue
            path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(folder, target))
            out[rel.get("Id", "")] = path
    return out


def _cell_text(row: list[str]) -> str:
    return " | ".join(c.replace("\n", " ").strip() for c in row)


# ---------------------------------------------------------------------------
# Word
# ---------------------------------------------------------------------------


def _docx_runs(p: ET.Element) -> str:
    parts = []
    for el in p.iter():
        if el.tag == W + "t":
            parts.append(el.text or "")
        elif el.tag == W + "tab":
            parts.append("\t")
        elif el.tag in (W + "br", W + "cr"):
            parts.append("\n")
    return "".join(parts)


def _docx_paragraph(p: ET.Element) -> str:
    text = _docx_runs(p)
    style = p.find(f"{W}pPr/{W}pStyle")
    name = (style.get(W + "val") or "") if style is not None else ""
    m = re.match(r"(?i)heading\s*(\d)", name)
    if m and text.strip():
        return "#" * min(int(m.group(1)), 6) + " " + text.strip()
    if name.lower() == "title" and text.strip():
        return "# " + text.strip()
    if (p.find(f"{W}pPr/{W}numPr") is not None or "list" in name.lower()) and text.strip():
        return "- " + text.strip()
    return text


def _docx_table(tbl: ET.Element) -> list[str]:
    rows = []
    for tr in tbl.findall(W + "tr"):
        cells = ["\n".join(_docx_runs(p) for p in tc.iter(W + "p")) for tc in tr.findall(W + "tc")]
        rows.append(_cell_text(cells))
    return rows


def _docx(z: zipfile.ZipFile) -> str:
    root = _xml(z, "word/document.xml")
    if root is None:
        raise DocumentError("This .docx file has no document body")
    body = root.find(W + "body")
    lines: list[str] = []
    for el in (body if body is not None else []):
        if el.tag == W + "p":
            lines.append(_docx_paragraph(el))
        elif el.tag == W + "tbl":
            lines.append("")
            lines.extend(_docx_table(el))
            lines.append("")
        elif el.tag == W + "sdt":  # content controls (e.g. a table of contents) wrap paragraphs
            for p in el.iter(W + "p"):
                lines.append(_docx_paragraph(p))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


# ---------------------------------------------------------------------------
# PowerPoint
# ---------------------------------------------------------------------------


def _pptx(z: zipfile.ZipFile) -> str:
    slides: list[str] = []
    pres = _xml(z, "ppt/presentation.xml")
    if pres is not None:
        rels = _rels(z, "ppt/presentation.xml")
        for sld in pres.iter(P + "sldId"):
            target = rels.get(sld.get(R_ID, ""))
            if target:
                slides.append(target)
    if not slides:  # fall back to file order
        names = [n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        slides = sorted(names, key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)))
    out = []
    for i, part in enumerate(slides, 1):
        root = _xml(z, part)
        if root is None:
            continue
        paras = []
        for p in root.iter(A + "p"):
            text = "".join(t.text or "" for t in p.iter(A + "t")).strip()
            if text:
                paras.append(text)
        out.append(f"## Slide {i}\n" + ("\n".join(paras) if paras else "(no text)"))
    if not out:
        raise DocumentError("This .pptx file has no slides")
    return "\n\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------


def _col_index(ref: str) -> int:
    n = 0
    for ch in ref:
        if not ch.isalpha():
            break
        n = n * 26 + (ord(ch.upper()) - 64)
    return n - 1


DATE_FORMAT_IDS = set(range(14, 23)) | {45, 46, 47}


def _date_styles(z: zipfile.ZipFile) -> set[int]:
    """Indexes of cell styles (the `s` attribute) that display a number as a date or time."""
    root = _xml(z, "xl/styles.xml")
    if root is None:
        return set()
    custom = {}
    for fmt in root.iter(S + "numFmt"):
        code = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", fmt.get("formatCode", "")).lower()
        custom[int(fmt.get("numFmtId", "0"))] = bool(re.search(r"[dmyhs]", code))
    out = set()
    xfs = root.find(S + "cellXfs")
    for i, xf in enumerate(xfs.findall(S + "xf") if xfs is not None else []):
        fid = int(xf.get("numFmtId", "0"))
        if fid in DATE_FORMAT_IDS or custom.get(fid):
            out.add(i)
    return out


def _excel_date(value: str, date1904: bool) -> str:
    try:
        serial = float(value)
    except ValueError:
        return value
    base = datetime.datetime(1904, 1, 1) if date1904 else datetime.datetime(1899, 12, 30)
    try:
        when = base + datetime.timedelta(days=serial)
    except OverflowError:
        return value
    if serial == int(serial):
        return when.date().isoformat()
    if serial < 1:
        return when.time().isoformat(timespec="seconds")
    return when.isoformat(sep=" ", timespec="seconds")


def _xlsx(z: zipfile.ZipFile) -> str:
    shared: list[str] = []
    sst = _xml(z, "xl/sharedStrings.xml")
    if sst is not None:
        for si in sst.findall(S + "si"):
            shared.append("".join(t.text or "" for t in si.iter(S + "t")))
    wb = _xml(z, "xl/workbook.xml")
    if wb is None:
        raise DocumentError("This .xlsx file has no workbook")
    rels = _rels(z, "xl/workbook.xml")
    pr = wb.find(S + "workbookPr")
    date1904 = pr is not None and pr.get("date1904") in ("1", "true")
    dates = _date_styles(z)
    out = []
    for sheet in wb.iter(S + "sheet"):
        name = sheet.get("name", "Sheet")
        part = rels.get(sheet.get(R_ID, ""))
        root = _xml(z, part) if part else None
        if root is None:
            continue
        rows, truncated = [], False
        for row in root.iter(S + "row"):
            if len(rows) >= MAX_SHEET_ROWS:
                truncated = True
                break
            cells: dict[int, str] = {}
            for c in row.findall(S + "c"):
                kind = c.get("t", "n")
                v = c.find(S + "v")
                if kind == "s" and v is not None and (v.text or "").isdigit():
                    idx = int(v.text)
                    val = shared[idx] if idx < len(shared) else ""
                elif kind == "inlineStr":
                    val = "".join(t.text or "" for t in c.iter(S + "t"))
                elif kind == "b" and v is not None:
                    val = "TRUE" if v.text == "1" else "FALSE"
                elif v is not None and v.text is not None:
                    val = v.text
                    if kind == "n" and int(c.get("s", "0") or 0) in dates:
                        val = _excel_date(val, date1904)
                elif c.find(S + "f") is not None and c.find(S + "f").text:
                    val = "=" + c.find(S + "f").text  # formula saved without a calculated value
                else:
                    val = ""
                cells[_col_index(c.get("r", "A"))] = val
            if any(x.strip() for x in cells.values()):
                width = max(cells) + 1
                rows.append(_cell_text([cells.get(i, "") for i in range(width)]))
        body = "\n".join(rows) if rows else "(empty sheet)"
        if truncated:
            body += f"\n… [stopped after {MAX_SHEET_ROWS} rows]"
        out.append(f"## Sheet: {name}\n{body}")
    if not out:
        raise DocumentError("This .xlsx file has no sheets")
    return "\n\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------


def _page_range(spec: str | None, count: int) -> range:
    if not spec:
        return range(count)
    m = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+)\s*)?", str(spec))
    if not m:
        raise DocumentError(f"pages must look like '3' or '2-5', not {spec!r}")
    start = int(m.group(1))
    end = int(m.group(2) or start)
    if start < 1 or end < start:
        raise DocumentError(f"Invalid page range {spec!r}")
    if start > count:
        raise DocumentError(f"The PDF has {count} pages")
    return range(start - 1, min(end, count))


def _pdf(path: Path, pages: str | None, max_chars: int) -> str:
    try:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError
    except ImportError:  # pragma: no cover - pypdf is a required dependency
        raise DocumentError("Reading PDFs needs the pypdf package: pip install pypdf") from None
    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted and not reader.decrypt(""):
            raise DocumentError("This PDF is password-protected")
        count = len(reader.pages)
    except PdfReadError as e:
        raise DocumentError(f"Could not read this PDF: {e}") from e
    out, size, last = [], 0, None
    wanted = _page_range(pages, count)
    for i in wanted:
        text = (reader.pages[i].extract_text() or "").strip()
        chunk = f"--- Page {i + 1} of {count} ---\n{text or '(no text on this page)'}"
        out.append(chunk)
        size += len(chunk)
        last = i
        if size >= max_chars:
            break
    result = "\n\n".join(out) + "\n"
    if len(result) > max_chars:
        result = result[:max_chars] + "\n… [page cut short]\n"
    if last is not None and last + 1 < wanted.stop:
        result += f"\n… [stopped at page {last + 1} of {count}; read more with pages=\"{last + 2}-{count}\"]\n"
    if not any(line.strip() and not line.startswith("--- Page") and line != "(no text on this page)"
               for line in result.splitlines()):
        result += "\n(No text layer found. This PDF is probably scanned images; text recognition (OCR) would be needed.)\n"
    return result
