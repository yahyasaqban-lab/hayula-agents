"""Tools the agent can call, described with JSON Schema for native tool calling."""

from __future__ import annotations

import html
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable

import requests

from hayula.documents import LEGACY_SUFFIXES, DocumentError, extract_text, is_document
from hayula.safety import Approver, assess_command, assess_python

IS_WINDOWS = platform.system() == "Windows"
USER_AGENT = "Mozilla/5.0 (compatible; HayulaAgents/3.1)"


@dataclass
class ToolResult:
    ok: bool
    output: str


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    handler: Callable[[dict], ToolResult | str]
    group: str

    def run(self, args: dict) -> ToolResult:
        try:
            out = self.handler(args)
        except PermissionError as e:
            return ToolResult(False, f"Permission denied: {e}")
        except (KeyError, TypeError, ValueError) as e:
            return ToolResult(False, f"Invalid arguments for {self.name}: {e}")
        except Exception as e:  # tools must never crash the loop
            return ToolResult(False, f"{type(e).__name__}: {e}")
        return out if isinstance(out, ToolResult) else ToolResult(True, str(out))


def _schema(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n… [truncated {len(text) - limit} characters]"


# ---------------------------------------------------------------------------
# Workspace
# ---------------------------------------------------------------------------


class Workspace:
    def __init__(self, root: Path, allow_outside: bool = False):
        self.root = Path(root).expanduser()
        self.root.mkdir(parents=True, exist_ok=True)
        self.root = self.root.resolve()
        self.allow_outside = allow_outside

    def resolve(self, path: str) -> Path:
        p = Path(str(path)).expanduser()
        if not p.is_absolute():
            p = self.root / p
        p = p.resolve()
        if not self.allow_outside and p != self.root and self.root not in p.parents:
            raise PermissionError(f"{path} is outside the workspace ({self.root})")
        return p

    def display(self, p: Path) -> str:
        try:
            return str(p.relative_to(self.root)) or "."
        except ValueError:
            return str(p)


# ---------------------------------------------------------------------------
# Context shared by all tools in one agent
# ---------------------------------------------------------------------------


@dataclass
class ToolContext:
    config: dict
    workspace: Workspace
    approver: Approver
    memory: Any = None  # MemoryStore | None
    spawn: Callable[[list[dict]], list[dict]] | None = None
    mcp: Any = None  # MCPManager | None
    depth: int = 0
    extra: dict = field(default_factory=dict)

    @property
    def sandbox(self) -> dict:
        return self.config.get("sandbox", {})


# ---------------------------------------------------------------------------
# Process execution (host or Docker sandbox)
# ---------------------------------------------------------------------------


def _docker_cmd(ctx: ToolContext, inner: list[str]) -> list[str]:
    docker = shutil.which("docker")
    if not docker:
        raise RuntimeError("sandbox.enabled is true but `docker` was not found on PATH")
    sb = ctx.sandbox
    return [
        docker, "run", "--rm", "-i",
        "-v", f"{ctx.workspace.root}:/workspace", "-w", "/workspace",
        *_skill_mounts(ctx),
        "--memory", str(sb.get("memory_limit", "2g")),
        "--network", str(sb.get("network", "bridge")),
        "--security-opt", "no-new-privileges",
        str(sb.get("image", "python:3.12-slim")),
        *inner,
    ]


def _skill_mounts(ctx: ToolContext) -> list[str]:
    """Skill folders are mounted read-only so skill scripts can run in the sandbox."""
    reg = ctx.extra.get("skills")
    out: list[str] = []
    for i, (root, _) in enumerate(reg.roots if reg else []):
        if root.is_dir():
            out += ["-v", f"{root.resolve()}:/skills/{i}:ro"]
    return out


def _run_process(argv: list[str], ctx: ToolContext, timeout: int) -> ToolResult:
    try:
        r = subprocess.run(
            argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, cwd=ctx.workspace.root, stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return ToolResult(False, f"Timed out after {timeout}s")
    except FileNotFoundError as e:
        return ToolResult(False, f"Could not start process: {e}")
    out = _clip(r.stdout or "", 8000)
    if r.stderr:
        out += "\n[stderr]\n" + _clip(r.stderr, 3000)
    out = out.strip() or "(no output)"
    return ToolResult(r.returncode == 0, f"exit code {r.returncode}\n{out}")


def _shell_argv(command: str) -> list[str]:
    if IS_WINDOWS:
        return ["powershell", "-NoProfile", "-NonInteractive", "-Command", command]
    return [shutil.which("bash") or "/bin/sh", "-c", command]


def run_command(ctx: ToolContext, args: dict) -> ToolResult:
    command = str(args["command"])
    timeout = max(1, min(int(args.get("timeout") or 120), 900))
    sandboxed = bool(ctx.sandbox.get("enabled"))
    reasons = [] if sandboxed and ctx.approver.policy == "ask" else assess_command(command)
    ok, note = ctx.approver.check("run a shell command", command, reasons)
    if not ok:
        return ToolResult(False, f"Not run. {note}")
    argv = _docker_cmd(ctx, ["sh", "-c", command]) if sandboxed else _shell_argv(command)
    return _run_process(argv, ctx, timeout)


def run_python(ctx: ToolContext, args: dict) -> ToolResult:
    code = str(args["code"])
    timeout = max(1, min(int(args.get("timeout") or 60), 900))
    sandboxed = bool(ctx.sandbox.get("enabled"))
    reasons = [] if sandboxed and ctx.approver.policy == "ask" else assess_python(code)
    ok, note = ctx.approver.check("run Python code", code, reasons)
    if not ok:
        return ToolResult(False, f"Not run. {note}")
    tmp_dir = ctx.workspace.root / ".hayula_tmp"
    tmp_dir.mkdir(exist_ok=True)
    fd, tmp = tempfile.mkstemp(suffix=".py", dir=tmp_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(code)
        if sandboxed:
            rel = Path(tmp).relative_to(ctx.workspace.root).as_posix()
            argv = _docker_cmd(ctx, ["python", f"/workspace/{rel}"])
        else:
            argv = [sys.executable, tmp]
        return _run_process(argv, ctx, timeout)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Filesystem
# ---------------------------------------------------------------------------


def read_file(ctx: ToolContext, args: dict) -> ToolResult:
    p = ctx.workspace.resolve(args["path"])
    if not p.is_file():
        return ToolResult(False, f"File not found: {args['path']}")
    limit = int(args.get("max_chars") or 20000)
    if is_document(p):
        try:
            text = extract_text(p, args.get("pages"), limit)
            return ToolResult(True, text if p.suffix.lower() == ".pdf" else _clip(text, limit))  # PDFs apply the limit per page
        except DocumentError as e:
            return ToolResult(False, str(e))
    if p.suffix.lower() in LEGACY_SUFFIXES:
        return ToolResult(False, f"{p.suffix} is an older format that can't be read directly. Convert it first, "
                                 f"e.g. `soffice --headless --convert-to {_modern(p.suffix)} {p.name}` (LibreOffice).")
    data = p.read_bytes()
    if b"\x00" in data[:4096]:
        return ToolResult(False, f"{args['path']} looks like a binary file ({len(data)} bytes)")
    text = data.decode("utf-8", errors="replace")
    offset = int(args.get("offset") or 0)
    if offset > 0:
        lines = text.splitlines(keepends=True)
        if offset > len(lines):
            return ToolResult(False, f"{args['path']} has only {len(lines)} lines")
        text = "".join(lines[offset - 1:])
    return ToolResult(True, _clip(text, limit))


def _modern(suffix: str) -> str:
    return {".doc": "docx", ".rtf": "docx", ".odt": "docx", ".ppt": "pptx", ".odp": "pptx"}.get(suffix.lower(), "xlsx")


def write_file(ctx: ToolContext, args: dict) -> ToolResult:
    p = ctx.workspace.resolve(args["path"])
    p.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if args.get("append") else "w"
    with open(p, mode, encoding="utf-8", newline="") as f:  # write exactly what was sent (no CRLF on Windows)
        f.write(str(args["content"]))
    return ToolResult(True, f"Wrote {len(str(args['content']))} characters to {ctx.workspace.display(p)}")


_edit_locks: dict[Path, threading.Lock] = {}
_edit_locks_guard = threading.Lock()


def _lock_for(p: Path) -> threading.Lock:
    with _edit_locks_guard:
        return _edit_locks.setdefault(p, threading.Lock())


def edit_file(ctx: ToolContext, args: dict) -> ToolResult:
    p = ctx.workspace.resolve(args["path"])
    old, new = str(args["old_text"]), str(args["new_text"])
    if not old:
        return ToolResult(False, "old_text is empty. To create or overwrite a file, use write_file.")
    if old == new:
        return ToolResult(False, "old_text and new_text are the same; nothing to change.")
    with _lock_for(p):  # parallel edits to one file must not overwrite each other
        if not p.is_file():
            return ToolResult(False, f"File not found: {args['path']}")
        try:
            text = p.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            return ToolResult(False, f"{args['path']} is not UTF-8 text, so it can't be edited safely.")
        if "\r\n" in text and "\r\n" not in old and "\n" in old:  # file uses Windows line endings
            old, new = old.replace("\n", "\r\n"), new.replace("\n", "\r\n")
        count = text.count(old)
        if count == 0:
            hint = ""
            if " ".join(old.split()) in " ".join(text.split()):
                hint = " The text exists with different spacing or line breaks; copy it exactly from read_file."
            return ToolResult(False, f"old_text was not found in {args['path']}.{hint} Read the file again and retry.")
        if count > 1 and not args.get("replace_all"):
            return ToolResult(False, f"old_text appears {count} times in {args['path']}. Add surrounding lines so it "
                                     "is unique, or set replace_all to change every occurrence.")
        updated = text.replace(old, new) if args.get("replace_all") else text.replace(old, new, 1)
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(updated)
    line = text[:text.index(old)].count("\n") + 1
    what = f"{count} occurrences" if count > 1 else f"line {line}"
    return ToolResult(True, f"Edited {ctx.workspace.display(p)} ({what}).")


SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", ".hayula_tmp",
             ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox", ".next", "dist", "build", ".idea"}
MAX_SCAN_FILES = 20000
MAX_SEARCH_BYTES = 2 * 1024 * 1024
SEARCH_SECONDS = 20


def _glob_regex(pattern: str) -> re.Pattern:
    """Glob -> regex on '/'-separated relative paths. '**' crosses folders; a pattern without '/' matches names."""
    pattern = pattern.replace("\\", "/").strip().removeprefix("./")
    if "/" not in pattern:
        pattern = "**/" + pattern
    out, i = [], 0
    while i < len(pattern):
        ch = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
            continue
        if pattern.startswith("**", i):
            out.append(".*")
            i += 2
            continue
        if ch == "*":
            out.append("[^/]*")
        elif ch == "?":
            out.append("[^/]")
        elif ch == "[" and "]" in pattern[i + 2:]:
            j = pattern.index("]", i + 2)
            body = pattern[i + 1:j]
            if body.startswith("!"):
                body = "^" + body[1:]
            out.append("[" + body.replace("\\", "\\\\") + "]")
            i = j
        else:
            out.append(re.escape(ch))
        i += 1
    return re.compile("".join(out) + r"\Z", re.IGNORECASE if IS_WINDOWS else 0)


def _walk_files(root: Path, deadline: float):
    """Yield (relative posix path, Path) for files under root, skipping tool/VCS folders."""
    seen = 0
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            seen += 1
            if seen > MAX_SCAN_FILES or time.monotonic() > deadline:
                return
            full = Path(folder) / name
            yield full.relative_to(root).as_posix(), full


def find_files(ctx: ToolContext, args: dict) -> ToolResult:
    root = ctx.workspace.resolve(args.get("path") or ".")
    if not root.is_dir():
        return ToolResult(False, f"Not a directory: {args.get('path')}")
    rx = _glob_regex(str(args["pattern"]))
    limit = max(1, min(int(args.get("max_results") or 100), 1000))
    found = []
    for rel, full in _walk_files(root, time.monotonic() + SEARCH_SECONDS):
        if rx.match(rel):
            try:
                found.append((full.stat().st_mtime, rel))
            except OSError:
                continue
    if not found:
        return ToolResult(True, f"No files match {args['pattern']!r}.")
    found.sort(key=lambda x: (-x[0], x[1]))  # newest first
    lines = [rel for _, rel in found[:limit]]
    if len(found) > limit:
        lines.append(f"… and {len(found) - limit} more (narrow the pattern or raise max_results)")
    return ToolResult(True, "\n".join(lines))


def search_files(ctx: ToolContext, args: dict) -> ToolResult:
    root = ctx.workspace.resolve(args.get("path") or ".")
    query = str(args["query"])
    if not query:
        return ToolResult(False, "query is empty.")
    flags = re.IGNORECASE if args.get("ignore_case") else 0
    try:
        rx = re.compile(query if args.get("regex") else re.escape(query), flags)
    except re.error as e:
        return ToolResult(False, f"Invalid regular expression: {e}. Set regex to false to search for the exact text.")
    name_rx = _glob_regex(str(args["glob"])) if args.get("glob") else None
    limit = max(1, min(int(args.get("max_results") or 100), 1000))
    if root.is_file():
        targets = [(root.name, root)]
    elif root.is_dir():
        targets = _walk_files(root, time.monotonic() + SEARCH_SECONDS)
    else:
        return ToolResult(False, f"Not found: {args.get('path')}")
    hits, total, files_hit = [], 0, set()
    for rel, full in targets:
        if name_rx and not name_rx.match(rel):
            continue
        try:
            if full.stat().st_size > MAX_SEARCH_BYTES:
                continue
            data = full.read_bytes()
        except OSError:
            continue
        if b"\x00" in data[:4096]:
            continue
        for n, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
            if rx.search(line):
                total += 1
                files_hit.add(rel)
                if len(hits) < limit:
                    text = line.strip()
                    hits.append(f"{rel}:{n}: {text[:200]}{'…' if len(text) > 200 else ''}")
    if not hits:
        return ToolResult(True, f"No matches for {query!r}.")
    summary = f"{total} matches in {len(files_hit)} files"
    if total > limit:
        summary += f" (showing the first {limit})"
    return ToolResult(True, "\n".join(hits) + "\n" + summary)


def _skill_folder_for_commands(ctx: ToolContext, skill) -> str:
    if ctx.sandbox.get("enabled"):
        return f"/skills/{skill.root_index}/{skill.path.name}"
    return str(skill.path)


def use_skill(ctx: ToolContext, args: dict) -> ToolResult:
    reg = ctx.extra.get("skills")
    skill = reg.get(args["name"]) if reg else None
    if skill is None:
        names = ", ".join(sorted(reg.skills)) if reg and reg.skills else "none"
        return ToolResult(False, f"No skill named {args['name']!r}. Available: {names}")
    rel = args.get("file")
    if rel:
        target = (skill.path / str(rel)).resolve()
        if skill.path not in target.parents or not target.is_file():
            return ToolResult(False, f"{rel!r} is not a file in the {skill.name} skill. Files: {', '.join(skill.files()) or 'none'}")
        if is_document(target):
            return ToolResult(True, _clip(extract_text(target), 40000))
        return ToolResult(True, _clip(target.read_text(encoding="utf-8", errors="replace"), 40000))
    folder = _skill_folder_for_commands(ctx, skill)
    files = skill.files()
    listing = "\n".join(f"- {f}" for f in files[:100])
    if len(files) > 100:
        listing += f"\n- … and {len(files) - 100} more"
    text = f"# Skill: {skill.name}\nSkill folder: {folder}\n"
    if files:
        text += ("Files in this skill (read one with use_skill and file=<path>; run scripts with their full path "
                 f"under the skill folder):\n{listing}\n")
    return ToolResult(True, text + "\n" + _clip(skill.instructions(), 40000))


def save_skill(ctx: ToolContext, args: dict) -> ToolResult:
    from hayula.skills import SkillError, user_skills_dir, write_user_skill

    reg = ctx.extra.get("skills")
    name = str(args["name"]).strip().lower()
    existing = reg.get(name) if reg else None
    action = "replace the existing" if existing and existing.source == "user" else "create the"
    if existing and existing.source != "user":
        action = f"override the {existing.source}"
    detail = f"{action} skill '{name}' in {user_skills_dir()}\n{args.get('description', '')}"
    ok, reason = ctx.approver.check("skill", detail, ["saves a skill that changes how the agent works in future runs"])
    if not ok:
        return ToolResult(False, f"Not saved: {reason or 'the user declined'}")
    try:
        folder = write_user_skill(name, args["description"], args["instructions"], args.get("files"))
    except SkillError as e:
        return ToolResult(False, f"Not saved: {e}")
    if reg:
        reg.refresh()
    return ToolResult(True, f"Saved skill '{name}' to {folder}. It is available now and in future runs.")


def list_skills(ctx: ToolContext, args: dict) -> ToolResult:
    reg = ctx.extra.get("skills")
    if reg is None or not reg.skills:
        return ToolResult(True, "No skills available.")
    q = str(args.get("query") or "").strip().lower()
    matches = [
        s for s in sorted(reg.skills.values(), key=lambda x: x.name)
        if not q or q in s.name.lower() or q in s.description.lower()
    ]
    if not matches:
        return ToolResult(True, f"No skills matching {q!r}.")
    return ToolResult(True, "\n".join(f"- {s.name}: {s.description}" for s in matches))


def list_dir(ctx: ToolContext, args: dict) -> ToolResult:
    p = ctx.workspace.resolve(args.get("path") or ".")
    if not p.is_dir():
        return ToolResult(False, f"Not a directory: {args.get('path')}")
    lines = []
    for item in sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))[:500]:
        if item.name == ".hayula_tmp":
            continue
        lines.append(f"{item.name}/" if item.is_dir() else f"{item.name}  ({item.stat().st_size} bytes)")
    return ToolResult(True, "\n".join(lines) or "(empty directory)")


# ---------------------------------------------------------------------------
# Web
# ---------------------------------------------------------------------------


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head", "template"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "pre"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        if tag in self.SKIP:
            self._skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if not self._skip:
            self.parts.append(data)

    def text(self) -> str:
        raw = "".join(self.parts)
        lines = [" ".join(line.split()) for line in raw.splitlines()]
        return "\n".join(line for line in lines if line)


def html_to_text(markup: str) -> tuple[str, str]:
    p = _TextExtractor()
    p.feed(markup)
    return p.title.strip(), p.text()


def _ddg_url(href: str) -> str:
    href = html.unescape(href)
    if href.startswith("//"):
        href = "https:" + href
    parsed = urllib.parse.urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        target = urllib.parse.parse_qs(parsed.query).get("uddg")
        if target:
            return target[0]
    return href


class _DDGParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.results: list[dict] = []
        self._field: str | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if tag == "a" and "result__a" in cls:
            self.results.append({"title": "", "url": _ddg_url(a.get("href", "")), "snippet": ""})
            self._field = "title"
        elif "result__snippet" in cls and self.results:
            self._field = "snippet"

    def handle_endtag(self, tag):
        if tag in ("a", "td", "div"):
            self._field = None

    def handle_data(self, data):
        if self._field and self.results:
            self.results[-1][self._field] += data


def web_search(ctx: ToolContext, args: dict) -> ToolResult:
    query = str(args["query"])
    scfg = ctx.config.get("tools", {}).get("search", {})
    n = max(1, min(int(args.get("max_results") or scfg.get("max_results") or 5), 20))
    brave_key = os.environ.get("BRAVE_API_KEY")
    if scfg.get("provider") == "brave" and brave_key:
        r = requests.get(
            "https://api.search.brave.com/res/v1/web/search",
            params={"q": query, "count": n},
            headers={"X-Subscription-Token": brave_key, "Accept": "application/json"},
            timeout=20,
        )
        r.raise_for_status()
        results = [
            {"title": w.get("title", ""), "url": w.get("url", ""), "snippet": html_to_text(w.get("description", ""))[1]}
            for w in r.json().get("web", {}).get("results", [])[:n]
        ]
    else:
        r = requests.post(
            "https://html.duckduckgo.com/html/", data={"q": query},
            headers={"User-Agent": USER_AGENT}, timeout=20,
        )
        r.raise_for_status()
        parser = _DDGParser()
        parser.feed(r.text)
        results = [
            {k: " ".join(v.split()) for k, v in res.items()} for res in parser.results if res["url"]
        ][:n]
    if not results:
        return ToolResult(False, f"No results for {query!r} (the search provider may be rate-limiting).")
    return ToolResult(True, json.dumps(results, ensure_ascii=False, indent=1))


def _playwright_available() -> bool:
    from hayula.browser import playwright_available

    return playwright_available()


def _get_browser_session(ctx: ToolContext):
    from hayula.browser import PlaywrightSession

    sess = ctx.extra.get("browser_session")
    if sess is None:
        bcfg = ctx.config.get("tools", {}).get("browser", {})
        headless = bcfg.get("headless", None)
        timeout_ms = int(bcfg.get("timeout_ms") or 30000)
        sess = PlaywrightSession(
            ctx.workspace.resolve,
            user_agent=USER_AGENT,
            headless=headless,
            timeout_ms=timeout_ms,
        )
        ctx.extra["browser_session"] = sess
    return sess


def browse(ctx: ToolContext, args: dict) -> ToolResult:
    url = str(args["url"]).strip()
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        return ToolResult(False, "Only http and https URLs can be browsed.")
    limit = int(args.get("max_chars") or 15000)
    engine = ctx.config.get("tools", {}).get("browser", {}).get("engine", "auto")
    use_pw = engine == "playwright" or (engine == "auto" and _playwright_available())
    if use_pw:
        from hayula.browser import BrowserError

        try:
            sess = _get_browser_session(ctx)
            out = sess.execute("navigate", url=url, max_chars=limit)
            return ToolResult(True, out)
        except BrowserError as e:
            if engine == "playwright":
                return ToolResult(False, str(e))
            # engine == "auto": fall back cleanly to HTTP requests if Chromium is missing
    r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
    if r.status_code >= 400:
        return ToolResult(False, f"HTTP {r.status_code} for {url}")
    ctype = r.headers.get("content-type", "")
    if "html" in ctype or not ctype:
        title, text = html_to_text(r.text)
    elif ctype.startswith("text/") or "json" in ctype or "xml" in ctype:
        title, text = "", r.text
    else:
        return ToolResult(False, f"{url} is {ctype}, not a web page")
    return ToolResult(True, _clip(f"# {title}\n{url}\n\n{text}" if title else f"{url}\n\n{text}", limit))


def browser_action(ctx: ToolContext, args: dict) -> ToolResult:
    """Execute an interactive Playwright browser action in a persistent session."""
    from hayula.browser import BrowserError

    engine = ctx.config.get("tools", {}).get("browser", {}).get("engine", "auto")
    if engine == "requests":
        return ToolResult(False, "Interactive browser_action is disabled when tools.browser.engine is 'requests'.")
    action = str(args["action"]).strip().lower()
    if action == "eval_js":
        script = str(args.get("script") or args.get("value") or "")
        ok, note = ctx.approver.check("run JavaScript in browser", script[:200], ["evaluates JavaScript in page context"])
        if not ok:
            return ToolResult(False, f"Not run. {note}")
    sess = _get_browser_session(ctx)
    try:
        out = sess.execute(
            action,
            url=args.get("url"),
            selector=args.get("selector"),
            value=args.get("value"),
            key=args.get("key"),
            path=args.get("path"),
            full_page=bool(args.get("full_page", False)),
            script=args.get("script"),
            direction=args.get("direction"),
            amount=args.get("amount"),
            state=args.get("state"),
            wait_until=args.get("wait_until"),
            timeout_ms=args.get("timeout_ms"),
            max_chars=args.get("max_chars"),
        )
        return ToolResult(True, out)
    except BrowserError as e:
        return ToolResult(False, str(e))


# ---------------------------------------------------------------------------
# Sub-agents and memory
# ---------------------------------------------------------------------------


def spawn_agents(ctx: ToolContext, args: dict) -> ToolResult:
    tasks = args["tasks"]
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")
    if ctx.spawn is None:
        return ToolResult(False, "Sub-agents are not available here.")
    tasks = [{"id": str(t.get("id") or f"task_{i + 1}"), "task": str(t["task"])} for i, t in enumerate(tasks[:8])]
    results = ctx.spawn(tasks)
    ok = all(r.get("status") == "completed" for r in results)
    return ToolResult(ok, json.dumps(results, ensure_ascii=False, indent=1))


def remember(ctx: ToolContext, args: dict) -> ToolResult:
    mid = ctx.memory.add(str(args["text"]), [str(t) for t in args.get("tags") or []])
    return ToolResult(True, f"Saved memory #{mid}")


def recall(ctx: ToolContext, args: dict) -> ToolResult:
    rows = ctx.memory.search(str(args.get("query") or ""), int(args.get("limit") or 5))
    if not rows:
        return ToolResult(True, "No matching memories.")
    return ToolResult(True, "\n".join(f"#{r['id']} ({r['created']}): {r['text']}" for r in rows))


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------


def build_tools(ctx: ToolContext) -> list[Tool]:
    enabled = set(ctx.config.get("tools", {}).get("enabled") or [])
    if ctx.depth > 0:
        enabled.discard("agents")  # no recursive fan-out
    if ctx.memory is None:
        enabled.discard("memory")
    if ctx.spawn is None:
        enabled.discard("agents")

    def bind(fn):
        return lambda args: fn(ctx, args)

    shell_name = "PowerShell" if IS_WINDOWS and not ctx.sandbox.get("enabled") else "sh/bash"
    where = "inside a Docker sandbox" if ctx.sandbox.get("enabled") else "on the user's machine"
    specs = [
        Tool("web_search", "Search the web. Returns a JSON list of {title, url, snippet}.",
             _schema({"query": {"type": "string"},
                      "max_results": {"type": "integer", "description": "1-20, default 5"}}, ["query"]),
             bind(web_search), "search"),
        Tool("browse", "Fetch a web page and return its readable text.",
             _schema({"url": {"type": "string", "description": "http(s) URL"},
                      "max_chars": {"type": "integer"}}, ["url"]),
             bind(browse), "browser"),
        Tool("browser_action",
             "Drive a persistent Playwright browser session for interactive automation and visual checks. "
             "Actions: navigate, snapshot, text, click, fill, type, press, select, wait_for, scroll, "
             "screenshot, eval_js, back, forward, reload, status, close.",
             _schema({
                 "action": {"type": "string", "description": "Action to perform (navigate, snapshot, click, fill, type, press, select, wait_for, scroll, screenshot, eval_js, text, back, forward, reload, status, close)"},
                 "url": {"type": "string", "description": "http(s) URL (for navigate or screenshot)"},
                 "selector": {"type": "string", "description": "Playwright/CSS selector (e.g. [data-testid='submit'], #email, text=Login)"},
                 "value": {"type": "string", "description": "Text or option value (for fill, type, select)"},
                 "key": {"type": "string", "description": "Keyboard key name (for press, e.g. Enter, Tab, Escape)"},
                 "path": {"type": "string", "description": "Workspace-relative PNG path (for screenshot)"},
                 "full_page": {"type": "boolean", "description": "Capture full scrollable page (for screenshot)"},
                 "script": {"type": "string", "description": "JavaScript expression (for eval_js)"},
                 "direction": {"type": "string", "description": "Scroll direction: down, up, top, bottom"},
                 "amount": {"type": "integer", "description": "Scroll pixels (default 600)"},
                 "state": {"type": "string", "description": "wait_for state: visible, hidden, attached, detached"},
                 "wait_until": {"type": "string", "description": "navigate wait_until: domcontentloaded, load, networkidle"},
                 "timeout_ms": {"type": "integer", "description": "Timeout in milliseconds (default 30000)"},
                 "max_chars": {"type": "integer", "description": "Max returned characters (default 15000)"},
             }, ["action"]),
             bind(browser_action), "browser"),
        Tool("run_command",
             f"Run a {shell_name} command {where}, with the workspace as the working directory. "
             "Returns the exit code and output. Risky commands may need the user's approval.",
             _schema({"command": {"type": "string"},
                      "timeout": {"type": "integer", "description": "seconds, default 120"}}, ["command"]),
             bind(run_command), "terminal"),
        Tool("read_file",
             "Read a file. Relative paths are relative to the workspace. Also reads documents as text: "
             "PDF, Word (.docx), PowerPoint (.pptx) and Excel (.xlsx).",
             _schema({"path": {"type": "string"},
                      "offset": {"type": "integer", "description": "text files: first line to return (1-based)"},
                      "pages": {"type": "string", "description": "PDFs: a page or range, e.g. '3' or '2-5'"},
                      "max_chars": {"type": "integer", "description": "default 20000"}}, ["path"]),
             bind(read_file), "filesystem"),
        Tool("edit_file",
             "Change part of a text file by replacing old_text with new_text. old_text must match the file exactly "
             "(copy it from read_file) and appear once, unless replace_all is set. Prefer this to rewriting a whole file.",
             _schema({"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"},
                      "replace_all": {"type": "boolean"}}, ["path", "old_text", "new_text"]),
             bind(edit_file), "filesystem"),
        Tool("find_files",
             "Find files by name with a glob pattern, newest first. '*.py' matches at any depth; "
             "'src/**/*.ts' matches under src. Skips .git, node_modules, virtual environments and caches.",
             _schema({"pattern": {"type": "string"},
                      "path": {"type": "string", "description": "folder to search, default: workspace root"},
                      "max_results": {"type": "integer", "description": "default 100"}}, ["pattern"]),
             bind(find_files), "filesystem"),
        Tool("search_files",
             "Search inside text files. Returns path:line: text for each matching line. "
             "query is exact text unless regex is true.",
             _schema({"query": {"type": "string"},
                      "path": {"type": "string", "description": "folder or file, default: workspace root"},
                      "glob": {"type": "string", "description": "only files matching this, e.g. '*.py'"},
                      "regex": {"type": "boolean", "description": "treat query as a Python regular expression"},
                      "ignore_case": {"type": "boolean"},
                      "max_results": {"type": "integer", "description": "default 100"}}, ["query"]),
             bind(search_files), "filesystem"),
        Tool("write_file", "Write a text file (creates parent folders). Set append to add to the end.",
             _schema({"path": {"type": "string"}, "content": {"type": "string"},
                      "append": {"type": "boolean"}}, ["path", "content"]),
             bind(write_file), "filesystem"),
        Tool("list_dir", "List a directory in the workspace.",
             _schema({"path": {"type": "string", "description": "default: workspace root"}}, []),
             bind(list_dir), "filesystem"),
        Tool("run_python", f"Run a Python script {where} and return its output. Print what you need to see.",
             _schema({"code": {"type": "string"}, "timeout": {"type": "integer"}}, ["code"]),
             bind(run_python), "code"),
        Tool("spawn_agents",
             "Run independent sub-tasks in parallel, each handled by its own sub-agent with the same tools. "
             "Returns each sub-agent's final answer. Give every task full context; sub-agents cannot see this conversation.",
             _schema({"tasks": {"type": "array", "items": _schema(
                 {"id": {"type": "string"}, "task": {"type": "string"}}, ["id", "task"])}}, ["tasks"]),
             bind(spawn_agents), "agents"),
        Tool("remember", "Save a durable fact to long-term memory for future runs.",
             _schema({"text": {"type": "string"}, "tags": {"type": "array", "items": {"type": "string"}}}, ["text"]),
             bind(remember), "memory"),
        Tool("recall", "Search long-term memory.",
             _schema({"query": {"type": "string"}, "limit": {"type": "integer"}}, ["query"]),
             bind(recall), "memory"),
    ]
    tools = [t for t in specs if t.group in enabled]
    if ctx.extra.get("skills") is not None:  # controlled by skills.enabled, not a tool group
        tools += [
            Tool("list_skills",
                 "List or search available skills by keyword.",
                 _schema({"query": {"type": "string", "description": "optional search keyword"}}, []),
                 bind(list_skills), "skills"),
            Tool("use_skill",
                 "Load a skill's instructions (see the Skills list), or read one of its files with file=<path>.",
                 _schema({"name": {"type": "string"},
                          "file": {"type": "string", "description": "a file inside the skill folder"}}, ["name"]),
                 bind(use_skill), "skills"),
            Tool("save_skill",
                 "Save reusable instructions as a skill in the user's skills folder, so future runs can use them. "
                 "Asks the user first. Use it when the user asks you to remember how to do something, or to make a skill.",
                 _schema({"name": {"type": "string", "description": "lowercase-with-dashes, e.g. weekly-report"},
                          "description": {"type": "string",
                                          "description": "one line: what it does and when to use it"},
                          "instructions": {"type": "string", "description": "Markdown instructions"},
                          "files": {"type": "object", "additionalProperties": {"type": "string"},
                                    "description": "optional extra files, relative path -> text (e.g. scripts)"}},
                         ["name", "description", "instructions"]),
                 bind(save_skill), "skills"),
        ]
    if (ctx.config.get("verify") or {}).get("enabled"):
        from hayula.verify import VerificationLedger
        from hayula.verify import write_handoff as _write_handoff

        def _v_status(_c: ToolContext, _a: dict) -> ToolResult:
            st = VerificationLedger(_c.workspace.root).status()
            return ToolResult(True, json.dumps(st, ensure_ascii=False, indent=2))

        def _v_add(_c: ToolContext, a: dict) -> ToolResult:
            row = VerificationLedger(_c.workspace.root).add(
                a["id"], a["property"], a.get("covers", "."), a["command"], kind=a.get("kind", "invariant")
            )
            return ToolResult(True, f"Added check '{row.id}' covering {row.covers} (hash {row.covers_hash}).")

        def _v_run(_c: ToolContext, a: dict) -> ToolResult:
            ledger = VerificationLedger(_c.workspace.root)
            if a.get("id"):
                res = ledger.run(a["id"], approver=_c.approver, timeout=int(a.get("timeout") or 120))
                return ToolResult(bool(res.get("passed", True)), json.dumps(res, ensure_ascii=False, indent=2))
            results = ledger.run_all(approver=_c.approver, timeout=int(a.get("timeout") or 120))
            ok = all(r.get("passed", False) for r in results) if results else True
            return ToolResult(ok, json.dumps(results, ensure_ascii=False, indent=2))

        def _v_red(_c: ToolContext, a: dict) -> ToolResult:
            res = VerificationLedger(_c.workspace.root).run_red(
                a["id"],
                command=a.get("command"),
                approver=_c.approver,
                timeout=int(a.get("timeout") or 120),
                note=a.get("note", "planted defect"),
            )
            return ToolResult(bool(res.get("ok")), json.dumps(res, ensure_ascii=False, indent=2))

        def _v_handoff(_c: ToolContext, a: dict) -> ToolResult:
            path = _write_handoff(
                _c.workspace.root,
                task=a.get("task", ""),
                done=list(a.get("done") or []),
                open_items=list(a.get("open_items") or []),
                next_steps=list(a.get("next_steps") or []),
            )
            return ToolResult(True, f"Wrote handoff checkpoint to {_c.workspace.display(path)}")

        tools += [
            Tool("verify_status", "Inspect the workspace verification ledger (verify/ledger.tsv) and live hash states.",
                 _schema({}, []), bind(_v_status), "verify"),
            Tool("verify_add", "Register a hash-tracked verification check in verify/ledger.tsv.",
                 _schema({
                     "id": {"type": "string", "description": "check id (lowercase letters, digits, -, _)"},
                     "property": {"type": "string", "description": "one-sentence invariant this check proves"},
                     "covers": {"type": "string", "description": "comma-separated workspace-relative files/dirs"},
                     "command": {"type": "string", "description": "shell command to execute"},
                     "kind": {"type": "string", "description": "invariant | unit | integration | contract | e2e | security"},
                 }, ["id", "property", "command"]), bind(_v_add), "verify"),
            Tool("verify_run", "Run one verification check by id (or all checks if id is omitted) and record signed evidence.",
                 _schema({"id": {"type": "string"}, "timeout": {"type": "integer"}}, []), bind(_v_run), "verify"),
            Tool("verify_red", "Run a check against a planted defect (must fail non-zero) to record red-proof.",
                 _schema({
                     "id": {"type": "string"},
                     "command": {"type": "string", "description": "optional failing command override"},
                     "note": {"type": "string", "description": "what defect was planted"},
                     "timeout": {"type": "integer"},
                 }, ["id"]), bind(_v_red), "verify"),
            Tool("write_handoff", "Write a stage-boundary checkpoint to .hayula/HANDOFF.md for clean session resumption.",
                 _schema({
                     "task": {"type": "string"},
                     "done": {"type": "array", "items": {"type": "string"}},
                     "open_items": {"type": "array", "items": {"type": "string"}},
                     "next_steps": {"type": "array", "items": {"type": "string"}},
                 }, ["task", "next_steps"]), bind(_v_handoff), "verify"),
        ]
    if ctx.mcp is not None:
        tools.extend(ctx.mcp.tools(ctx.approver))
    return tools


def run_tool_calls(tools: dict[str, Tool], calls: list, parallel: bool = True) -> list[tuple[Any, ToolResult, float]]:
    """Run tool calls, in parallel when there are several. Keeps the original order."""

    def one(call):
        start = time.monotonic()
        tool = tools.get(call.name)
        if tool is None:
            res = ToolResult(False, f"Unknown tool {call.name!r}. Available: {', '.join(sorted(tools))}")
        elif "_invalid_json" in call.arguments:
            res = ToolResult(False, f"Arguments were not valid JSON: {call.arguments['_invalid_json'][:300]}")
        else:
            res = tool.run(call.arguments)
        return call, res, time.monotonic() - start

    if not parallel or len(calls) < 2:
        return [one(c) for c in calls]
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=min(len(calls), 8)) as ex:
        return list(ex.map(one, calls))
