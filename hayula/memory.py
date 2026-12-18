"""Persistent memory: a small SQLite store with full-text search."""

from __future__ import annotations

import re
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from hayula.config import hayula_home

_WORD = re.compile(r"\w+", re.UNICODE)


class MemoryStore:
    def __init__(self, path: Path | None = None, project: str = "default"):
        self.path = Path(path).expanduser() if path else hayula_home() / "memory.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.project = project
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

    def add(self, text: str, tags: list[str] | None = None) -> int:
        text = text.strip()
        if not text:
            raise ValueError("memory text is empty")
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

    def forget(self, memory_id: int) -> bool:
        with self._lock, self._db:
            cur = self._db.execute("DELETE FROM memories WHERE id = ? AND project = ?", (memory_id, self.project))
            return cur.rowcount > 0

    def close(self) -> None:
        self._db.close()


def open_store(cfg: dict) -> MemoryStore:
    m = cfg.get("memory", {})
    return MemoryStore(m.get("path"), m.get("project") or "default")
