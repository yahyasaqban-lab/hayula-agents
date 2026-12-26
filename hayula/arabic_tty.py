"""Zero-dependency Arabic contextual reshaper & ANSI-safe BiDi reorderer for Termux.

Stock Android Termux renders characters left-to-right cell-by-cell without HarfBuzz
shaping or Unicode BiDi reordering. When Termux (or UTA_RTL_SHAPING / HAYULA_RTL_SHAPING)
is active, this module converts logical UTF-8 Arabic text into connected Unicode
Presentation Forms in visual RTL order while preserving ANSI SGR colours, leading
bullets/indentation, Latin words, paths, identifiers, and numbers in LTR order.
"""

from __future__ import annotations

import atexit
import os
import re
import unicodedata

# Matches unshaped Arabic letters (excludes Presentation Forms U+FB50..U+FEFF
# and punctuation like ، ؛ ؟ so shaping is strictly idempotent).
_UNSHAPED_ARABIC_RE = re.compile(r"[\u0621-\u063A\u0641-\u064A\u066E-\u06D3]")
_ARABIC_ANY_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFEFF]")
_SGR_RE = re.compile(r"\x1b\[[0-9;]*m")
_NON_SGR_ESC_RE = re.compile(r"\x1b(?!\[[0-9;]*m)")
_PREFIX_RE = re.compile(r"^\s*(?:(?:[✓✗⚠❌✅•▸▶→←🔧↳│]|\d+[.)]|[-*])\s+)?")

_MIRROR_MAP = {
    "(": ")", ")": "(",
    "[": "]", "]": "[",
    "{": "}", "}": "{",
    "<": ">", ">": "<",
    "«": "»", "»": "«",
}

_LAM_ALEF_MAP = {
    "\u0622": "لآ",
    "\u0623": "لأ",
    "\u0625": "لإ",
    "\u0627": "لا",
}

_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}

# Standard VTE/freedesktop implicit terminal BiDi mode (DECSET 2501) and env signals.
DECSET_BIDI_DISABLE = "\x1b[?2501l"
DECSET_BIDI_ENABLE = "\x1b[?2501h"
_NATIVE_BIDI_ENVS = ("TERMUX_BIDI", "TERMUX_APP__BIDI_ENABLED", "VTE_BIDI")


def _build_forms() -> dict[str, dict[str, str]]:
    """Build contextual Presentation Forms lookup table using stdlib unicodedata."""
    forms: dict[str, dict[str, str]] = {}
    for cp in list(range(0xFE80, 0xFEFD)) + list(range(0xFB50, 0xFBC0)):
        ch = chr(cp)
        name = unicodedata.name(ch, "")
        if not name:
            continue
        norm = unicodedata.normalize("NFKC", ch)
        if name.endswith("FINAL FORM"):
            kind = "FIN"
        elif name.endswith("INITIAL FORM"):
            kind = "INI"
        elif name.endswith("MEDIAL FORM"):
            kind = "MED"
        elif name.endswith("ISOLATED FORM"):
            kind = "ISO"
        else:
            continue
        forms.setdefault(norm, {}).setdefault(kind, ch)
    # Tatweel joins on both sides without changing glyph
    forms["\u0640"] = {"ISO": "\u0640", "FIN": "\u0640", "INI": "\u0640", "MED": "\u0640"}
    return forms


_FORMS = _build_forms()


def _joins_left(ch: str) -> bool:
    info = _FORMS.get(ch)
    return bool(info and "INI" in info and "MED" in info)


def _joins_right(ch: str) -> bool:
    info = _FORMS.get(ch)
    return bool(info and "FIN" in info)


def is_termux() -> bool:
    return bool(os.environ.get("TERMUX_VERSION")) or "com.termux" in os.environ.get("PREFIX", "")


def has_native_terminal_bidi() -> bool:
    """Return True when the host terminal advertises native BiDi + shaping support."""
    for key in _NATIVE_BIDI_ENVS:
        val = os.environ.get(key)
        if val is not None:
            low = val.strip().lower()
            if low in _TRUTHY:
                return True
            if low in _FALSY:
                return False
    return False


def rtl_shaping_enabled() -> bool:
    for env_key in ("UTA_RTL_SHAPING", "HAYULA_RTL_SHAPING"):
        val = os.environ.get(env_key)
        if val is not None:
            low = val.strip().lower()
            if low in _TRUTHY:
                return True
            if low in _FALSY:
                return False
    if has_native_terminal_bidi():
        return False
    return is_termux()


def has_unshaped_arabic(text: str) -> bool:
    return bool(text and _UNSHAPED_ARABIC_RE.search(text))


def _is_combining(ch: str) -> bool:
    return bool(ch) and unicodedata.combining(ch) != 0


def _shape_clusters(styled_chars: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Group combining marks with base chars and reshape Arabic letters + Lam-Alef ligatures."""
    # First group base + combining marks (harakat are transparent to joining).
    raw_clusters: list[tuple[str, str, str]] = []  # (base, marks, style)
    for ch, style in styled_chars:
        if _is_combining(ch) and raw_clusters:
            b, m, st = raw_clusters[-1]
            raw_clusters[-1] = (b, m + ch, st)
        else:
            raw_clusters.append((ch, "", style))

    out: list[tuple[str, str]] = []
    n = len(raw_clusters)
    i = 0
    while i < n:
        base, marks, style = raw_clusters[i]
        prev_base = raw_clusters[i - 1][0] if i > 0 else ""
        # Check mandatory Lam-Alef ligature (ل + optional marks + آ/أ/إ/ا)
        if base == "\u0644" and i + 1 < n and raw_clusters[i + 1][0] in _LAM_ALEF_MAP:
            next_base, next_marks, _ = raw_clusters[i + 1]
            lig_key = _LAM_ALEF_MAP[next_base]
            lig_forms = _FORMS.get(lig_key, {})
            connect_prev = _joins_left(prev_base)
            glyph = lig_forms.get("FIN" if connect_prev else "ISO", lig_key)
            out.append((glyph + marks + next_marks, style))
            i += 2
            continue

        info = _FORMS.get(base)
        if info:
            next_base = raw_clusters[i + 1][0] if i + 1 < n else ""
            connect_prev = _joins_left(prev_base) and _joins_right(base)
            connect_next = _joins_left(base) and _joins_right(next_base)
            if connect_prev and connect_next and "MED" in info:
                glyph = info["MED"]
            elif connect_prev and "FIN" in info:
                glyph = info["FIN"]
            elif connect_next and "INI" in info:
                glyph = info["INI"]
            else:
                glyph = info.get("ISO", base)
            out.append((glyph + marks, style))
        else:
            out.append((base + marks, style))
        i += 1
    return out


def _cluster_dir(cluster_text: str) -> str:
    """Return strong direction 'R', 'L', or neutral 'N' for a shaped cluster."""
    ch = cluster_text[0] if cluster_text else ""
    if not ch:
        return "N"
    if _ARABIC_ANY_RE.match(ch):
        # Arabic-Indic and Extended Arabic-Indic digits stay LTR
        if "\u0660" <= ch <= "\u0669" or "\u06F0" <= ch <= "\u06F9":
            return "L"
        if ch in ("\u060C", "\u061B", "\u061F"):  # ، ؛ ؟
            return "R"
        return "R"
    if ch.isdigit():
        return "L"
    bd = unicodedata.bidirectional(ch)
    if bd in ("R", "AL"):
        return "R"
    if bd == "L":
        return "L"
    return "N"


def _is_ident_connector(ch: str) -> bool:
    return ch in ("_", "/", "\\", ".", ":", "-", "@", "+", "=", "%")


def _reorder_clusters(clusters: list[tuple[str, str]]) -> list[tuple[str, str]]:
    if not clusters:
        return []
    dirs = [_cluster_dir(txt) for txt, _ in clusters]

    # Treat identifier connectors (e.g. HAYULA_SHA256, ~/.uta/app, 3.2.0) and leading path prefixes (/tmp/...) as LTR.
    for i, (txt, _) in enumerate(clusters):
        if dirs[i] == "N" and _is_ident_connector(txt):
            left_l = i > 0 and dirs[i - 1] == "L"
            right_l = i + 1 < len(clusters) and dirs[i + 1] == "L"
            if left_l and right_l:
                dirs[i] = "L"
            elif txt in ("/", "~", ".") and right_l and not (i > 0 and dirs[i - 1] == "R"):
                dirs[i] = "L"
        elif dirs[i] == "N" and txt == "~" and i + 1 < len(clusters) and clusters[i + 1][0] == "/":
            dirs[i] = "L"

    # Base direction = first strong character on the line
    base_dir = "L"
    for d in dirs:
        if d in ("R", "L"):
            base_dir = d
            break

    # Resolve neutral characters using BiDi N1/N2 rule
    n = len(dirs)
    resolved = list(dirs)
    i = 0
    while i < n:
        if resolved[i] != "N":
            i += 1
            continue
        j = i
        while j < n and resolved[j] == "N":
            j += 1
        left = resolved[i - 1] if i > 0 else base_dir
        right = resolved[j] if j < n else base_dir
        fill = left if left == right else base_dir
        for k in range(i, j):
            resolved[k] = fill
        i = j

    # Group contiguous clusters by resolved direction
    runs: list[tuple[str, list[tuple[str, str]]]] = []
    for cl, d in zip(clusters, resolved):
        if runs and runs[-1][0] == d:
            runs[-1][1].append(cl)
        else:
            runs.append((d, [cl]))

    # Mirror paired brackets and reverse clusters inside RTL runs
    visual_runs: list[tuple[str, list[tuple[str, str]]]] = []
    for d, items in runs:
        if d == "R":
            mirrored = []
            for txt, st in reversed(items):
                if len(txt) == 1 and txt in _MIRROR_MAP:
                    txt = _MIRROR_MAP[txt]
                elif txt and txt[0] in _MIRROR_MAP:
                    txt = _MIRROR_MAP[txt[0]] + txt[1:]
                mirrored.append((txt, st))
            visual_runs.append((d, mirrored))
        else:
            visual_runs.append((d, items))

    if base_dir == "R":
        visual_runs.reverse()

    out: list[tuple[str, str]] = []
    for _, items in visual_runs:
        out.extend(items)
    return out


def _split_styled(text: str) -> list[tuple[str, str]]:
    """Parse ANSI SGR codes into (char, active_sgr_state) tuples."""
    styled: list[tuple[str, str]] = []
    active = ""
    pos = 0
    for m in _SGR_RE.finditer(text):
        chunk = text[pos:m.start()]
        for ch in chunk:
            styled.append((ch, active))
        code = m.group(0)
        if code in ("\x1b[0m", "\x1b[m"):
            active = ""
        else:
            active += code
        pos = m.end()
    for ch in text[pos:]:
        styled.append((ch, active))
    return styled


def _emit_styled(clusters: list[tuple[str, str]]) -> str:
    parts: list[str] = []
    cur_style = ""
    for txt, style in clusters:
        if style != cur_style:
            if cur_style:
                parts.append("\x1b[0m")
            if style:
                parts.append(style)
            cur_style = style
        parts.append(txt)
    if cur_style:
        parts.append("\x1b[0m")
    return "".join(parts)


def reshape_arabic(text: str) -> str:
    """Contextually reshape Arabic letters & Lam-Alef ligatures without BiDi reordering."""
    if not has_unshaped_arabic(text):
        return text
    styled = _split_styled(text)
    shaped = _shape_clusters(styled)
    return _emit_styled(shaped)


def shape_line(line: str) -> str:
    """Shape and visually reorder a single terminal line (ANSI SGR safe, idempotent)."""
    if not line or not has_unshaped_arabic(line):
        return line
    if _NON_SGR_ESC_RE.search(line):
        return line

    styled = _split_styled(line)
    plain = "".join(ch for ch, _ in styled)
    m = _PREFIX_RE.match(plain)
    prefix_len = m.end() if m else 0
    # Do not lock prefix if prefix contains Arabic (shouldn't happen) or nothing follows
    if prefix_len >= len(styled):
        return line

    prefix_part = _emit_styled(styled[:prefix_len]) if prefix_len else ""
    body_styled = styled[prefix_len:]
    body_plain = plain[prefix_len:]
    if not has_unshaped_arabic(body_plain):
        return line

    shaped = _shape_clusters(body_styled)
    visual = _reorder_clusters(shaped)
    return prefix_part + _emit_styled(visual)


def shape_text(text: str) -> str:
    """Shape multi-line text while preserving original line endings."""
    if not text or not has_unshaped_arabic(text):
        return text
    parts = re.split(r"(\r\n|\n|\r)", text)
    return "".join(shape_line(p) if i % 2 == 0 else p for i, p in enumerate(parts))


class ArabicTTYStream:
    """Line-buffered stdout/stderr wrapper applying Termux Arabic shaping on the fly.

    Passes non-Arabic chunks straight through with zero buffering when no partial
    Arabic line is buffered. Exposes `raw_stream` so PinnedScreen can unwrap it.
    """

    def __init__(self, stream):
        self.raw_stream = getattr(stream, "raw_stream", stream)
        self._buf = ""
        self._bidi_toggled = False
        if bool(getattr(self.raw_stream, "isatty", lambda: False)()):
            try:
                self.raw_stream.write(DECSET_BIDI_DISABLE)
                self.raw_stream.flush()
                self._bidi_toggled = True
                atexit.register(self._restore_bidi)
            except Exception:
                pass

    def _restore_bidi(self) -> None:
        if self._bidi_toggled:
            self._bidi_toggled = False
            try:
                self.raw_stream.write(DECSET_BIDI_ENABLE)
                self.raw_stream.flush()
            except Exception:
                pass

    def write(self, s: str) -> int:
        if not s:
            return 0
        if not self._buf and not has_unshaped_arabic(s):
            return self.raw_stream.write(s)
        self._buf += s
        if "\n" not in self._buf and "\r" not in self._buf:
            return len(s)
        parts = re.split(r"(\r\n|\n|\r)", self._buf)
        # Keep trailing incomplete segment buffered unless it has no Arabic
        tail = parts.pop()
        if parts:
            self.raw_stream.write(shape_text("".join(parts)))
        if tail and not has_unshaped_arabic(tail):
            self.raw_stream.write(tail)
            self._buf = ""
        else:
            self._buf = tail
        return len(s)

    def flush(self) -> None:
        if self._buf:
            self.raw_stream.write(shape_text(self._buf))
            self._buf = ""
        self.raw_stream.flush()

    def isatty(self) -> bool:
        return bool(getattr(self.raw_stream, "isatty", lambda: False)())

    def __getattr__(self, name: str):
        return getattr(self.raw_stream, name)
