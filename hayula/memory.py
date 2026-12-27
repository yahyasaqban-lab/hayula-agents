"""Persistent memory: a small SQLite store with full-text search and deterministic privacy guard."""

from __future__ import annotations

import importlib.util
import os
import re
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from hayula.config import hayula_home

_WORD = re.compile(r"\w+", re.UNICODE)

# Built-in Tier-2 fallback patterns (used when sibling hayula-siyaq/guard.py is not present)
_FALLBACK_FORBIDDEN: list[tuple[str, re.Pattern[str]]] = [
    ("private_key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    (
        "api_key",
        re.compile(
            r"\b(?:sk-(?:proj-|ant-|live-|test-)?[A-Za-z0-9_-]{16,}"
            r"|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}"
            r"|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{16,}"
            r"|xox[baprs]-[A-Za-z0-9-]{12,}|AIza[0-9A-Za-z_-]{35}|hf_[A-Za-z0-9]{20,})\b"
        ),
    ),
    ("jwt_token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{20,}", re.IGNORECASE)),
    (
        "credential_assignment",
        re.compile(
            r"(?:\b(?:password|passwd|pwd|secret_?key|api_?key|access_?token|refresh_?token)"
            r"\s*(?:is|=|:)\s*|(?:كلمة\s*المرور|كلمة\s*السر|الرقم\s*السري)\s*(?:هي|هو|=|:)?\s*)"
            r"(?!\[?REDACTED|placeholder|example|your[_-]|none|null|\*+|<[^>]+>)['\"]?[^\s'\",;]{4,}['\"]?",
            re.IGNORECASE,
        ),
    ),
    ("iban", re.compile(r"\b[A-Z]{2}\d{2}(?:[\s-]?[A-Z0-9]){11,30}\b")),
    ("gov_id", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
]
_CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")


def _luhn(digits: str) -> bool:
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    for i, ch in enumerate(digits[::-1]):
        n = int(ch)
        if i % 2 == 1:
            n = n * 2 - (9 if n * 2 > 9 else 0)
        total += n
    return total % 10 == 0


class _BuiltinGuard:
    def check(self, text: str) -> dict[str, Any]:
        cats = [c for c, p in _FALLBACK_FORBIDDEN if p.search(text)]
        if any(_luhn(re.sub(r"[^0-9]", "", m.group(0))) for m in _CARD_RE.finditer(text)):
            cats.append("payment_card")
        if cats:
            uniq = sorted(set(cats))
            return {
                "allowed": False,
                "blocked": True,
                "categories": uniq,
                "severity": "P0",
                "reason": "Blocked by MemoryGuard (sensitive data not persisted): " + ", ".join(uniq),
            }
        return {"allowed": True, "blocked": False, "categories": [], "severity": "ok", "reason": ""}

    def audit_entries(self, entries: list[dict[str, Any]]) -> dict[str, Any]:
        p0, p1, p2 = [], [], []
        seen: set[str] = set()
        for item in entries:
            eid = item.get("id", "?")
            txt = str(item.get("text", "") or "").strip()
            v = self.check(txt)
            if v["blocked"]:
                p0.append({"id": eid, "severity": "P0", "issue": "sensitive_data", "categories": v["categories"], "action": "delete_or_redact"})
            elif not txt:
                p1.append({"id": eid, "severity": "P1", "issue": "empty_entry", "action": "delete"})
            elif txt.lower() in seen:
                p1.append({"id": eid, "severity": "P1", "issue": "near_duplicate", "action": "merge_or_remove"})
            else:
                seen.add(txt.lower())
                if len(txt) < 12:
                    p2.append({"id": eid, "severity": "P2", "issue": "low_reuse_or_transient", "preview": txt[:60], "action": "review_or_prune"})
        return {"total": len(entries), "p0_count": len(p0), "p1_count": len(p1), "p2_count": len(p2), "healthy": not p0 and not p1, "findings": {"P0": p0, "P1": p1, "P2": p2}}


def _load_guard():
    repo_parent = Path(__file__).resolve().parent.parent.parent
    candidates = [
        Path(os.environ["HAYULA_SIYAQ_PATH"]).expanduser() / "guard.py" if os.environ.get("HAYULA_SIYAQ_PATH") else None,
        repo_parent / "hayula-siyaq" / "guard.py",
        Path.home() / "hayula-siyaq" / "guard.py",
    ]
    for gp in candidates:
        if gp and gp.is_file():
            try:
                spec = importlib.util.spec_from_file_location("_hayula_siyaq_guard", str(gp))
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    cls = getattr(mod, "MemoryGuard", None)
                    if cls is not None:
                        return cls()
            except Exception:
                continue
    return _BuiltinGuard()


class MemoryStore:
    def __init__(self, path: Path | None = None, project: str = "default"):
        self.path = Path(path).expanduser() if path else hayula_home() / "memory.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.project = project
        self.guard = _load_guard()
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._fts = True
        with self._db:
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS memories ("
                "id INTEGER PRIMARY KEY, project TEXT NOT NULL, text TEXT NOT NULL, "
                "tags TEXT NOT NULL DEFAULT '', created TEXT NOT NULL)"
            )
            try:
                self._db.execute(
                    "CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5("
                    "text, tags, content='memories', content_rowid='id', tokenize='unicode61')"
                )
                self._db.executescript(
                    """
                    CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
                      INSERT INTO memories_fts(rowid, text, tags) VALUES (new.id, new.text, new.tags);
                    END;
                    CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
                      INSERT INTO memories_fts(memories_fts, rowid, text, tags)
                      VALUES ('delete', old.id, old.text, old.tags);
                    END;
                    """
                )
            except sqlite3.OperationalError:
                self._fts = False  # SQLite built without FTS5: fall back to LIKE

    def add(self, text: str, tags: list[str] | None = None, *, enforce_guard: bool = True) -> int:
        text = text.strip()
        if not text:
            raise ValueError("memory text is empty")
        if enforce_guard:
            verdict = self.guard.check(text)
            if verdict["blocked"]:
                raise ValueError(verdict["reason"])
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT INTO memories(project, text, tags, created) VALUES (?, ?, ?, ?)",
                (self.project, text, " ".join(tags or []), datetime.now().isoformat(timespec="seconds")),
            )
            return int(cur.lastrowid)

    def search(self, query: str, limit: int = 5) -> list[dict]:
        words = _WORD.findall(query or "")
        if not words:
            return self.recent(limit)
        with self._lock:
            if self._fts:
                match = " OR ".join('"' + w.replace('"', "") + '"' for w in words[:20])
                rows = self._db.execute(
                    "SELECT m.* FROM memories_fts f JOIN memories m ON m.id = f.rowid "
                    "WHERE memories_fts MATCH ? AND m.project = ? ORDER BY bm25(memories_fts) LIMIT ?",
                    (match, self.project, limit),
                ).fetchall()
            else:
                clause = " OR ".join("text LIKE ? OR tags LIKE ?" for _ in words)
                params: list = []
                for w in words:
                    params += [f"%{w}%", f"%{w}%"]
                rows = self._db.execute(
                    f"SELECT * FROM memories WHERE project = ? AND ({clause}) ORDER BY id DESC LIMIT ?",
                    (self.project, *params, limit),
                ).fetchall()
        return [dict(r) for r in rows]

    def recent(self, limit: int = 20) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM memories WHERE project = ? ORDER BY id DESC LIMIT ?", (self.project, limit)
            ).fetchall()
        return [dict(r) for r in rows]

    def audit(self, limit: int = 500) -> dict[str, Any]:
        """Audit stored memories into P0 (sensitive), P1 (duplicate/empty), P2 (transient)."""
        return self.guard.audit_entries(self.recent(limit))

    def forget(self, memory_id: int) -> bool:
        with self._lock, self._db:
            cur = self._db.execute("DELETE FROM memories WHERE id = ? AND project = ?", (memory_id, self.project))
            return cur.rowcount > 0

    def close(self) -> None:
        self._db.close()


def open_store(cfg: dict) -> MemoryStore:
    m = cfg.get("memory", {})
    return MemoryStore(m.get("path"), m.get("project") or "default")
