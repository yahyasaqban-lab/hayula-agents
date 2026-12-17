"""Run traces: one JSONL file per run, one event per line."""

from __future__ import annotations

import json
import secrets as _secrets
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from hayula.config import hayula_home

RUN_ID_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")


def runs_dir() -> Path:
    return hayula_home() / "runs"


def new_run_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-") + _secrets.token_hex(3)


def valid_run_id(run_id: str) -> bool:
    return bool(run_id) and len(run_id) <= 64 and set(run_id) <= RUN_ID_CHARS


Listener = Callable[[dict], None]


class Tracer:
    def __init__(self, run_id: str | None = None, path: Path | None = None, agent: str = "main"):
        self.run_id = run_id or new_run_id()
        self.path = path or runs_dir() / f"{self.run_id}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.agent = agent
        self._lock = threading.Lock()
        self._listeners: list[Listener] = []
        self._seq = [0]

    def child(self, agent: str) -> "Tracer":
        c = Tracer.__new__(Tracer)
        c.run_id, c.path, c.agent = self.run_id, self.path, agent
        c._lock, c._listeners, c._seq = self._lock, self._listeners, self._seq
        return c

    def add_listener(self, fn: Listener) -> None:
        self._listeners.append(fn)

    def emit(self, type: str, **data: Any) -> dict:
        with self._lock:
            self._seq[0] += 1
            event = {"seq": self._seq[0], "ts": time.time(), "type": type, "agent": self.agent, **data}
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")
        for fn in list(self._listeners):
            try:
                fn(event)
            except Exception:
                pass
        return event


def read_events(path: Path, after: int = 0) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue  # partially written line; picked up on the next read
            if ev.get("seq", 0) > after:
                out.append(ev)
    return out


def summarize(path: Path) -> dict:
    events = read_events(path)
    start = next((e for e in events if e["type"] in ("plan_start", "run_start") and e.get("agent") == "main"), {})
    end = next((e for e in reversed(events) if e["type"] == "run_end" and e.get("agent") == "main"), None)
    return {
        "run_id": path.stem,
        "task": start.get("task", ""),
        "provider": start.get("provider"),
        "model": start.get("model"),
        "started": start.get("ts", path.stat().st_mtime),
        "status": end.get("status") if end else "running",
        "result": (end or {}).get("result", "")[:500],
        "events": len(events),
    }


def list_runs(limit: int = 50) -> list[dict]:
    d = runs_dir()
    if not d.is_dir():
        return []
    files = sorted(d.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    return [summarize(p) for p in files]
