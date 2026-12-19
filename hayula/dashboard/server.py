"""Local web dashboard.

Security model:
- Listens on 127.0.0.1 by default.
- Every /api request needs the random token printed at start-up (Authorization: Bearer ...).
- The Host header must name this server, which blocks DNS-rebinding attacks.
- No CORS headers, so other websites cannot read responses.
- Only a fixed list of static files is served.
- There is no endpoint that runs arbitrary shell commands; tasks go through the
  agent and its approval policy, and approvals are answered in the dashboard.
- API keys are write-only: they go to secure storage and are never sent back.
"""

from __future__ import annotations

import copy
import hmac
import json
import secrets
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlparse

from hayula import __version__
from hayula.config import PROVIDERS, hayula_home, load_config, read_raw, resolve_model, save_config
from hayula.safety import POLICIES, Approver
from hayula.trace import Tracer, list_runs, read_events, runs_dir, valid_run_id

STATIC_DIR = Path(__file__).parent / "static"
STATIC_FILES = {"/": ("index.html", "text/html; charset=utf-8"),
                "/index.html": ("index.html", "text/html; charset=utf-8"),
                "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                "/style.css": ("style.css", "text/css; charset=utf-8")}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; connect-src 'self'; img-src 'self' data:; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
MAX_BODY = 1_000_000


class DashboardApprover(Approver):
    """Asks the dashboard user: emits an approval_request event and waits for the answer."""

    def __init__(self, policy: str, tracer: Tracer, timeout: float = 600):
        super().__init__(policy)
        self.tracer, self.timeout = tracer, timeout
        self.pending: dict[str, dict] = {}

    def ask(self, kind, detail, reasons):
        req_id = secrets.token_hex(4)
        slot = {"event": threading.Event(), "approved": False}
        self.pending[req_id] = slot
        self.tracer.emit("approval_request", request_id=req_id, kind=kind, detail=detail, reasons=reasons)
        answered = slot["event"].wait(self.timeout)
        self.pending.pop(req_id, None)
        approved = answered and slot["approved"]
        self.tracer.emit("approval_decision", request_id=req_id, approved=approved, timed_out=not answered)
        if approved:
            return True, ""
        return False, "No answer from the dashboard in time." if not answered else "The user declined this action."

    def answer(self, req_id: str, approved: bool) -> bool:
        slot = self.pending.get(req_id)
        if not slot:
            return False
        slot["approved"] = approved
        slot["event"].set()
        return True


class LiveRun:
    def __init__(self, run_id: str, tracer: Tracer, approver: DashboardApprover):
        self.run_id, self.tracer, self.approver = run_id, tracer, approver
        self.cancel = threading.Event()
        self.thread: threading.Thread | None = None

    @property
    def done(self) -> bool:
        return self.thread is not None and not self.thread.is_alive()


class Dashboard:
    def __init__(self, config_path: str | None = None, agent_factory: Callable | None = None, token: str | None = None):
        self.config_path = config_path
        self.token = token or secrets.token_urlsafe(32)
        self.agent_factory = agent_factory
        self.runs: dict[str, LiveRun] = {}
        self.allowed_hosts: set[str] = set()

    # -- config -------------------------------------------------------------

    def config(self) -> tuple[dict, Path | None]:
        return load_config(self.config_path)

    def public_config(self) -> dict:
        from hayula.keystore import has_api_key

        cfg, path = self.config()
        out = copy.deepcopy(cfg)
        out["model"].pop("api_key", None)
        provider, model = resolve_model(cfg)
        out["model"]["model"] = model
        return {"config": out, "path": str(path) if path else None, "has_api_key": has_api_key(provider, cfg),
                "providers": {k: {"model": v["model"], "needs_key": bool(v["env"])} for k, v in PROVIDERS.items()}}

    def update_config(self, data: dict) -> dict:
        from hayula.keystore import set_api_key

        _, path = self.config()
        target = path if path and path.suffix in (".yaml", ".yml") else hayula_home() / "config.yaml"
        raw = read_raw(target) if target.is_file() else {}
        model = raw.get("model") if isinstance(raw.get("model"), dict) else {}
        if "provider" in data:
            if data["provider"] not in PROVIDERS:
                raise ValueError("unknown provider")
            if data["provider"] != model.get("provider"):
                model.pop("model", None)
            model["provider"] = data["provider"]
        if data.get("model"):
            model["model"] = str(data["model"])[:200]
        raw["model"] = model
        if "approval" in data:
            if data["approval"] not in POLICIES:
                raise ValueError("unknown approval policy")
            raw.setdefault("safety", {})["approval"] = data["approval"]
        if "language" in data:
            if data["language"] not in ("auto", "ar", "en"):
                raise ValueError("unknown language")
            raw.setdefault("agent", {})["language"] = data["language"]
        stored = None
        if data.get("api_key"):
            provider = model.get("provider") or "deepseek"
            stored = set_api_key(provider, str(data["api_key"]).strip())
            model.pop("api_key", None)  # drop any old plain-text key
        save_config(raw, target)
        return {"ok": True, "path": str(target), "key_stored_in": stored}

    # -- runs ---------------------------------------------------------------

    def start_run(self, task: str, plan: bool) -> str:
        from hayula.agent import make_agent

        cfg, _ = self.config()
        tracer = Tracer()
        approver = DashboardApprover(cfg["safety"]["approval"], tracer)
        live = LiveRun(tracer.run_id, tracer, approver)

        def work():
            memory = mcp = None
            try:
                if self.agent_factory:
                    agent = self.agent_factory(cfg, plan=plan, approver=approver, tracer=tracer, cancel=live.cancel)
                else:
                    from hayula.cli import _open_resources

                    memory, mcp = _open_resources(cfg)
                    agent = make_agent(cfg, plan=plan, approver=approver, tracer=tracer, memory=memory,
                                       mcp=mcp, cancel=live.cancel)
                agent.run(task)
            except Exception as e:
                tracer.emit("error", error=f"{type(e).__name__}: {e}")
                tracer.emit("run_end", status="error", result=str(e), steps=0)
            finally:
                if mcp:
                    mcp.close()
                if memory:
                    memory.close()

        live.thread = threading.Thread(target=work, daemon=True, name=f"run-{tracer.run_id}")
        self.runs[tracer.run_id] = live
        live.thread.start()
        return tracer.run_id

    def status(self) -> dict:
        from hayula.keystore import has_api_key

        cfg, path = self.config()
        provider, model = resolve_model(cfg)
        ollama = "unknown"
        if provider == "ollama":
            try:
                with urllib.request.urlopen("http://127.0.0.1:11434/api/version", timeout=1.5):
                    ollama = "online"
            except Exception:
                ollama = "offline"
        return {"version": __version__, "configured": path is not None, "config_path": str(path) if path else None,
                "provider": provider, "model": model, "has_api_key": has_api_key(provider, cfg),
                "needs_key": bool(PROVIDERS.get(provider, {}).get("env")),
                "approval": cfg["safety"]["approval"], "sandbox": bool(cfg["sandbox"].get("enabled")),
                "ollama": ollama, "python": sys.version.split()[0], "runs_dir": str(runs_dir()),
                "active_runs": [r for r, live in self.runs.items() if not live.done]}


def make_handler(app: Dashboard):
    class Handler(BaseHTTPRequestHandler):
        server_version = "HayulaDashboard"
        sys_version = ""

        def log_message(self, fmt, *args):  # quiet; never log tokens
            pass

        # -- plumbing ------------------------------------------------------

        def _headers(self, code: int, ctype: str, length: int | None = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            if length is not None:
                self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", CSP)
            self.end_headers()

        def _json(self, data, code=200):
            body = json.dumps(data, ensure_ascii=False, default=str).encode()
            self._headers(code, "application/json; charset=utf-8", len(body))
            self.wfile.write(body)

        def _host_ok(self) -> bool:
            return (self.headers.get("Host") or "").lower() in app.allowed_hosts

        def _origin_ok(self) -> bool:
            origin = self.headers.get("Origin")
            if not origin:
                return True
            return urlparse(origin).netloc.lower() in app.allowed_hosts

        def _authed(self) -> bool:
            auth = self.headers.get("Authorization") or ""
            given = auth[7:] if auth.startswith("Bearer ") else ""
            return hmac.compare_digest(given.encode(), app.token.encode())

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                raise ValueError("request too large")
            if not length:
                return {}
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                raise ValueError("expected application/json")
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("expected a JSON object")
            return data

        def _guard(self) -> bool:
            if not self._host_ok():
                self._json({"error": "bad host"}, 403)
                return False
            if self.path.startswith("/api/"):
                if not self._origin_ok():
                    self._json({"error": "bad origin"}, 403)
                    return False
                if not self._authed():
                    self._json({"error": "unauthorized"}, 401)
                    return False
            return True

        # -- routes --------------------------------------------------------

        def do_GET(self):
            if not self._guard():
                return
            url = urlparse(self.path)
            path = url.path
            if path in STATIC_FILES:
                name, ctype = STATIC_FILES[path]
                body = (STATIC_DIR / name).read_bytes()
                self._headers(200, ctype, len(body))
                self.wfile.write(body)
            elif path == "/api/status":
                self._json(app.status())
            elif path == "/api/config":
                self._json(app.public_config())
            elif path == "/api/runs":
                self._json({"runs": list_runs(100)})
            elif path.startswith("/api/runs/") and path.endswith("/events"):
                run_id = path.split("/")[3]
                if not valid_run_id(run_id):
                    return self._json({"error": "bad run id"}, 400)
                after = int((parse_qs(url.query).get("after") or ["0"])[0] or 0)
                follow = (parse_qs(url.query).get("follow") or ["1"])[0] == "1"
                self._stream_events(run_id, after, follow)
            elif path == "/api/memory":
                from hayula.memory import open_store

                cfg, _ = app.config()
                q = (parse_qs(url.query).get("q") or [""])[0]
                store = open_store(cfg)
                try:
                    rows = store.search(q, 50) if q else store.recent(50)
                finally:
                    store.close()
                self._json({"memories": rows})
            else:
                self._json({"error": "not found"}, 404)

        def _stream_events(self, run_id: str, after: int, follow: bool):
            path = runs_dir() / f"{run_id}.jsonl"
            if not path.is_file() and run_id not in app.runs:
                return self._json({"error": "run not found"}, 404)
            self._headers(200, "application/x-ndjson; charset=utf-8")
            deadline = time.monotonic() + 3600
            try:
                while True:
                    finished = False
                    for ev in read_events(path, after):
                        after = ev["seq"]
                        self.wfile.write((json.dumps(ev, ensure_ascii=False, default=str) + "\n").encode())
                        if ev["type"] == "run_end" and ev.get("agent") == "main":
                            finished = True
                    self.wfile.flush()
                    live = app.runs.get(run_id)
                    if finished or not follow or (live is None) or time.monotonic() > deadline:
                        break
                    if live.done and not read_events(path, after):
                        break
                    time.sleep(0.4)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_POST(self):
            if not self._guard():
                return
            path = urlparse(self.path).path
            try:
                data = self._body()
            except (ValueError, json.JSONDecodeError) as e:
                return self._json({"error": str(e)}, 400)
            try:
                if path == "/api/config":
                    return self._json(app.update_config(data))
                if path == "/api/runs":
                    task = str(data.get("task") or "").strip()
                    if not task:
                        return self._json({"error": "task is empty"}, 400)
                    return self._json({"run_id": app.start_run(task[:20000], bool(data.get("plan")))})
                parts = path.strip("/").split("/")
                # /api/runs/<id>/cancel  |  /api/runs/<id>/approvals/<req>
                if len(parts) >= 4 and parts[:2] == ["api", "runs"] and valid_run_id(parts[2]):
                    live = app.runs.get(parts[2])
                    if live is None:
                        return self._json({"error": "run is not active"}, 404)
                    if parts[3] == "cancel":
                        live.cancel.set()
                        for slot in list(live.approver.pending.values()):
                            slot["event"].set()  # unblock and deny
                        return self._json({"ok": True})
                    if parts[3] == "approvals" and len(parts) == 5:
                        ok = live.approver.answer(parts[4], bool(data.get("approve")))
                        return self._json({"ok": ok}, 200 if ok else 404)
                return self._json({"error": "not found"}, 404)
            except ValueError as e:
                return self._json({"error": str(e)}, 400)

    return Handler


def build_server(app: Dashboard, host: str = "127.0.0.1", port: int = 5050) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), make_handler(app))
    server.daemon_threads = True
    real_port = server.server_address[1]
    names = {"127.0.0.1", "localhost", "[::1]"}
    if host not in ("0.0.0.0", "::", ""):
        names.add(host)
    app.allowed_hosts = {f"{n}:{real_port}" for n in names}
    return server


def serve(host: str = "127.0.0.1", port: int = 5050, config_path: str | None = None, open_browser: bool = True) -> int:
    app = Dashboard(config_path)
    if host not in ("127.0.0.1", "localhost", "::1"):
        print(f"  ⚠ Listening on {host}: anyone who can reach this address and has the token can run tasks.")
    server = build_server(app, host, port)
    real_port = server.server_address[1]
    url = f"http://127.0.0.1:{real_port}/#token={app.token}"
    print("\n  🐉 Hayula Agents dashboard")
    print("  ─────────────────────────")
    print(f"  Open: {url}")
    print("  (the link contains a one-time access token; don't share it)")
    print("  Stop: Ctrl+C\n", flush=True)
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Dashboard stopped.\n")
    finally:
        server.server_close()
    return 0
