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
- File upload/download is limited to the workspace folder (even when the agent is allowed
  outside it), downloads are always sent as attachments, and uploads never overwrite a
  file unless asked.
"""

from __future__ import annotations

import copy
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, quote, urlparse

from hayula import __version__
from hayula.config import PROVIDERS, hayula_home, load_config, read_raw, resolve_model, save_config, workspace_path
from hayula.safety import POLICIES, Approver
from hayula.trace import Tracer, list_runs, read_events, runs_dir, valid_run_id

STATIC_DIR = Path(__file__).parent / "static"
STATIC_FILES = {"/": ("index.html", "text/html; charset=utf-8"),
                "/index.html": ("index.html", "text/html; charset=utf-8"),
                "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                "/rich-ui.js": ("rich-ui.js", "text/javascript; charset=utf-8"),
                "/style.css": ("style.css", "text/css; charset=utf-8"),
                "/emblem-dark.svg": ("emblem-dark.svg", "image/svg+xml"),
                "/tabooq-badger-dark.svg": ("tabooq-badger-dark.svg", "image/svg+xml"),
                "/tabooq-walk-sheet-dark.png": ("tabooq-walk-sheet-dark.png", "image/png")}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; connect-src 'self'; img-src 'self' data: blob:; "
       "media-src 'self' blob:; frame-src 'self' blob:; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
VIDEO_MEDIA_TYPES = {
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
}
MAX_BODY = 1_000_000
MAX_UPLOAD = 200 * 1024 * 1024
CHUNK = 1024 * 1024
WINDOWS_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def web_path(ws, p: Path) -> str:
    """Workspace-relative path with forward slashes on every OS ('' for the root)."""
    rel = p.relative_to(ws.root).as_posix()
    return "" if rel == "." else rel


def safe_filename(name: str) -> str:
    """A bare file name from whatever the browser sent: no folders, control characters or reserved names."""
    name = re.split(r"[\\/]", str(name))[-1]
    name = "".join(ch for ch in name if ch >= " " and ch not in '<>:"|?*').strip().rstrip(". ")
    if not name or name in (".", "..") or name.split(".")[0].lower() in WINDOWS_RESERVED:
        raise ValueError("invalid file name")
    if len(name.encode("utf-8")) > 200:
        stem, dot, ext = name.rpartition(".")
        name = (stem if dot else name)[:100] + (dot + ext[:20] if dot else "")
    return name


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
        self.video_jobs: dict[str, Any] = {}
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

    # -- workspace files ------------------------------------------------------

    def workspace(self):
        from hayula.tools import Workspace

        cfg, _ = self.config()
        return Workspace(workspace_path(cfg), allow_outside=False)

    def list_files(self, rel: str) -> dict:
        ws = self.workspace()
        folder = ws.resolve(rel or ".")
        if not folder.is_dir():
            raise FileNotFoundError(rel)
        entries = []
        for item in folder.iterdir():
            if item.name.startswith(".hayula") or item.name == ".DS_Store":
                continue
            try:
                st = item.stat()
                ws.resolve(str(item))  # skip links that point outside the workspace
            except (OSError, PermissionError):
                continue
            entries.append({"name": item.name, "dir": item.is_dir(), "size": None if item.is_dir() else st.st_size,
                            "modified": st.st_mtime})
        entries.sort(key=lambda e: (not e["dir"], e["name"].lower()))
        return {"root": str(ws.root), "path": web_path(ws, folder), "entries": entries[:2000]}

    def file_for_download(self, rel: str) -> Path:
        p = self.workspace().resolve(rel)
        if not p.is_file():
            raise FileNotFoundError(rel)
        return p

    def save_upload(self, folder_rel: str, name: str, stream, length: int, overwrite: bool, rename: bool = False) -> dict:
        ws = self.workspace()
        folder = ws.resolve(folder_rel or ".")
        folder.mkdir(parents=True, exist_ok=True)
        target = ws.resolve(str(folder / safe_filename(name)))
        if target.exists() and rename and not overwrite:
            stem, suffix, n = target.stem, target.suffix, 2
            while target.exists():
                target = target.with_name(f"{stem} ({n}){suffix}")
                n += 1
        if target.exists() and not overwrite:
            raise FileExistsError(web_path(ws, target))
        tmp = target.with_name(f".hayula-upload-{secrets.token_hex(4)}-{target.name}")
        remaining = length
        try:
            with open(tmp, "wb") as f:
                while remaining > 0:
                    chunk = stream.read(min(CHUNK, remaining))
                    if not chunk:
                        raise ValueError("upload ended early")
                    f.write(chunk)
                    remaining -= len(chunk)
            os.replace(tmp, target)
        finally:
            if tmp.exists():
                tmp.unlink()
        return {"ok": True, "path": web_path(ws, target), "size": length}

    # -- skills -------------------------------------------------------------

    def skills(self) -> dict:
        from hayula.skills import SkillRegistry, user_skills_dir

        cfg, _ = self.config()
        enabled = (cfg.get("skills") or {}).get("enabled", True)
        reg = SkillRegistry.from_config(cfg)
        return {"enabled": enabled, "user_dir": str(user_skills_dir()), "problems": reg.problems,
                "skills": [{"name": s.name, "description": s.description, "source": s.source, "files": len(s.files())}
                           for s in sorted(reg.skills.values(), key=lambda s: s.name)]}

    def skill(self, name: str) -> dict:
        from hayula.skills import SkillRegistry

        cfg, _ = self.config()
        s = SkillRegistry.from_config(cfg).get(name)
        if s is None:
            raise FileNotFoundError(name)
        return {"name": s.name, "description": s.description, "source": s.source, "path": str(s.path),
                "files": s.files(), "instructions": s.instructions()}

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

    # -- video studio -------------------------------------------------------

    def video_status(self) -> dict:
        from hayula import video_studio as vs

        ws = self.workspace()
        ws.root.mkdir(parents=True, exist_ok=True)
        discovered = vs.discover_projects(ws.root)
        return {
            "doctor": vs.doctor(),
            "templates": vs.list_templates(),
            "projects": discovered["projects"],
            "media": discovered["media"],
            "jobs": [j.to_dict() for j in list(self.video_jobs.values())[-12:]],
        }

    def video_create_project(self, data: dict) -> dict:
        from hayula import video_studio as vs

        ws = self.workspace()
        ws.root.mkdir(parents=True, exist_ok=True)
        name = str(data.get("name") or "").strip()
        if not name:
            raise ValueError("project name is required")
        return vs.init_project(
            ws.root,
            name=name,
            template_id=str(data.get("template") or "motion-promo-ar"),
            aspect=str(data.get("aspect") or "16:9"),
            lang=str(data.get("lang")) if data.get("lang") else None,
            title=str(data.get("title") or ""),
            subtitle=str(data.get("subtitle") or ""),
            duration=float(data["duration"]) if data.get("duration") else None,
            fps=int(data["fps"]) if data.get("fps") else None,
        )

    def video_get_project(self, rel: str) -> dict:
        ws = self.workspace()
        folder = ws.resolve(rel)
        if not folder.is_dir():
            raise FileNotFoundError(rel)
        meta = {}
        if (folder / "project.json").is_file():
            try:
                meta = json.loads((folder / "project.json").read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        settings_js = (folder / "settings.js").read_text(encoding="utf-8", errors="replace") if (folder / "settings.js").is_file() else ""
        edit_plan = (folder / "edit_plan.json").read_text(encoding="utf-8", errors="replace") if (folder / "edit_plan.json").is_file() else ""
        preview_html = ""
        if (folder / "index.html").is_file():
            raw_html = (folder / "index.html").read_text(encoding="utf-8", errors="replace")
            # Inline settings.js so sandboxed iframe srcdoc can preview without network/origin access
            if settings_js and '<script src="./settings.js"></script>' in raw_html:
                safe_js = settings_js.replace("</script>", "<\\/script>")
                preview_html = raw_html.replace('<script src="./settings.js"></script>', f"<script>\n{safe_js}\n</script>", 1)
            else:
                preview_html = raw_html
        renders = sorted(
            (web_path(ws, p) for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in (".mp4", ".webm")),
            reverse=True,
        )
        stills = sorted(
            (web_path(ws, p) for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg")),
            reverse=True,
        )
        return {
            "path": web_path(ws, folder),
            "project": meta,
            "settings_js": settings_js,
            "edit_plan": edit_plan,
            "preview_html": preview_html,
            "renders": renders[:30],
            "stills": stills[:30],
        }

    def video_save_settings(self, data: dict) -> dict:
        ws = self.workspace()
        rel = str(data.get("path") or "").strip()
        if not rel:
            raise ValueError("path is required")
        folder = ws.resolve(rel)
        if not folder.is_dir():
            raise FileNotFoundError(rel)
        kind = str(data.get("file") or "settings.js")
        if kind not in ("settings.js", "edit_plan.json"):
            raise ValueError("only settings.js or edit_plan.json can be edited here")
        content = str(data.get("content") or "")
        if len(content.encode("utf-8")) > 250_000:
            raise ValueError("file content exceeds 250 KB limit")
        if kind == "edit_plan.json":
            json.loads(content)  # validate JSON before writing
        target = ws.resolve(str(folder / kind))
        target.write_text(content, encoding="utf-8")
        return {"ok": True, "path": web_path(ws, target)}

    def video_start_job(self, data: dict) -> dict:
        from hayula import video_studio as vs

        ws = self.workspace()
        kind = str(data.get("kind") or "render").strip().lower()
        if kind not in ("still", "render", "cut_silence", "montage", "filmstrip", "verify"):
            raise ValueError(f"unsupported video job kind: {kind!r}")
        rel = str(data.get("path") or "").strip()
        if not rel:
            raise ValueError("path is required")
        target = ws.resolve(rel)
        if not target.exists():
            raise FileNotFoundError(rel)

        job_id = f"vid-{secrets.token_hex(4)}"
        job = vs.RenderJob(job_id=job_id, kind=kind, target=web_path(ws, target), message="Starting...")
        self.video_jobs[job_id] = job

        def progress(pct: float, msg: str) -> None:
            job.progress = max(0.0, min(1.0, float(pct)))
            job.message = msg

        def work() -> None:
            try:
                ts = time.strftime("%Y%m%d-%H%M%S")
                if kind == "still":
                    at_s = float(data.get("at") if data.get("at") is not None else 1.5)
                    out = (target if target.is_dir() else target.parent) / "renders" / f"look_test_{ts}.png"
                    res = vs.render_look_test(target, out, time_s=at_s)
                    res["output_rel"] = web_path(ws, Path(res["output"]))
                elif kind == "render":
                    engine = str(data.get("engine") or "auto")
                    out = (target if target.is_dir() else target.parent) / "renders" / f"render_{ts}.mp4"
                    res = vs.render_html_video(target, out, engine=engine, progress_cb=progress)
                    res["output_rel"] = web_path(ws, Path(res["output"]))
                    sheet = out.with_name(f"qa_{ts}.png")
                    qa = vs.verify_video(out, contact_sheet_out=sheet)
                    qa["contact_sheet_rel"] = web_path(ws, sheet) if sheet.is_file() else None
                    res["qa"] = qa
                elif kind == "cut_silence":
                    out = target.with_name(f"{target.stem}_clean_{ts}.mp4")
                    res = vs.auto_cut_silence(
                        target,
                        out,
                        noise_db=float(data.get("noise_db") or -32.0),
                        min_silence_s=float(data.get("min_silence") or 0.45),
                    )
                    res["output_rel"] = web_path(ws, Path(res["output"]))
                elif kind == "montage":
                    plan_path = target / "edit_plan.json" if target.is_dir() else target
                    out = plan_path.parent / "renders" / f"montage_{ts}.mp4"
                    res = vs.montage_assemble(plan_path, out, progress_cb=progress)
                    res["output_rel"] = web_path(ws, Path(res["output"]))
                elif kind == "filmstrip":
                    out = target.with_name(f"{target.stem}_filmstrip_{ts}.png")
                    res = vs.extract_filmstrip(target, out)
                    res["output_rel"] = web_path(ws, Path(res["output"]))
                else:  # verify
                    sheet = target.with_name(f"{target.stem}_qa_{ts}.png")
                    res = vs.verify_video(target, contact_sheet_out=sheet)
                    res["contact_sheet_rel"] = web_path(ws, sheet) if sheet.is_file() else None
                job.result = res
                job.progress = 1.0
                job.status = "completed"
                job.message = "Completed"
            except Exception as e:
                job.status = "error"
                job.error = f"{type(e).__name__}: {e}"
                job.message = job.error
            finally:
                job.finished_at = time.time()

        threading.Thread(target=work, daemon=True, name=f"video-{job_id}").start()
        return {"job_id": job_id, "job": job.to_dict()}

    def video_media_file(self, rel: str) -> tuple[Path, str]:
        p = self.workspace().resolve(rel)
        if not p.is_file():
            raise FileNotFoundError(rel)
        ctype = VIDEO_MEDIA_TYPES.get(p.suffix.lower())
        if not ctype:
            raise PermissionError("unsupported media type")
        return p, ctype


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
            if path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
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
            elif path == "/api/files":
                rel = (parse_qs(url.query).get("path") or [""])[0]
                try:
                    self._json(app.list_files(rel))
                except PermissionError:
                    self._json({"error": "outside the workspace"}, 403)
                except (FileNotFoundError, NotADirectoryError):
                    self._json({"error": "folder not found"}, 404)
            elif path == "/api/files/download":
                self._download((parse_qs(url.query).get("path") or [""])[0])
            elif path == "/api/skills":
                self._json(app.skills())
            elif path.startswith("/api/skills/"):
                try:
                    self._json(app.skill(path.rsplit("/", 1)[1]))
                except FileNotFoundError:
                    self._json({"error": "skill not found"}, 404)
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
            elif path == "/api/video/status":
                self._json(app.video_status())
            elif path == "/api/video/project":
                rel = (parse_qs(url.query).get("path") or [""])[0]
                try:
                    self._json(app.video_get_project(rel))
                except PermissionError:
                    self._json({"error": "outside the workspace"}, 403)
                except FileNotFoundError:
                    self._json({"error": "project not found"}, 404)
            elif path.startswith("/api/video/jobs/"):
                job_id = path.rsplit("/", 1)[1]
                job = app.video_jobs.get(job_id)
                if job is None:
                    self._json({"error": "job not found"}, 404)
                else:
                    self._json(job.to_dict())
            elif path == "/api/video/media":
                self._serve_media((parse_qs(url.query).get("path") or [""])[0])
            else:
                self._json({"error": "not found"}, 404)

        def _serve_media(self, rel: str):
            try:
                p, ctype = app.video_media_file(rel)
            except PermissionError:
                return self._json({"error": "forbidden media path"}, 403)
            except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
                return self._json({"error": "media not found"}, 404)
            size = p.stat().st_size
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(size))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
            self.end_headers()
            try:
                with open(p, "rb") as f:
                    while chunk := f.read(CHUNK):
                        self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _download(self, rel: str):
            try:
                p = app.file_for_download(rel)
            except PermissionError:
                return self._json({"error": "outside the workspace"}, 403)
            except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
                return self._json({"error": "file not found"}, 404)
            size = p.stat().st_size
            ascii_name = "".join(ch if 32 <= ord(ch) < 127 and ch not in '"\\' else "_" for ch in p.name)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(size))
            self.send_header("Content-Disposition", f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(p.name)}")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
            self.end_headers()
            try:
                with open(p, "rb") as f:
                    while chunk := f.read(CHUNK):
                        self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _upload(self, url):
            q = parse_qs(url.query)
            try:
                length = int(self.headers.get("Content-Length") or -1)
            except ValueError:
                length = -1
            if length < 0:
                return self._json({"error": "Content-Length required"}, 411)
            if length > MAX_UPLOAD:
                return self._json({"error": f"file is larger than {MAX_UPLOAD // (1024 * 1024)} MB"}, 413)
            if not (self.headers.get("Content-Type") or "").startswith("application/octet-stream"):
                return self._json({"error": "expected application/octet-stream"}, 415)
            try:
                result = app.save_upload((q.get("path") or [""])[0], (q.get("name") or [""])[0], self.rfile, length,
                                         (q.get("overwrite") or ["0"])[0] == "1", (q.get("rename") or ["0"])[0] == "1")
            except PermissionError:
                return self._json({"error": "outside the workspace"}, 403)
            except FileExistsError as e:
                return self._json({"error": "a file with this name already exists", "path": str(e)}, 409)
            except ValueError as e:
                return self._json({"error": str(e)}, 400)
            self._json(result)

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
            url = urlparse(self.path)
            path = url.path
            if path == "/api/files/upload":
                return self._upload(url)  # raw body, not JSON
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
                if path == "/api/video/projects":
                    return self._json(app.video_create_project(data))
                if path == "/api/video/project/settings":
                    return self._json(app.video_save_settings(data))
                if path == "/api/video/render":
                    return self._json(app.video_start_job(data))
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
            except PermissionError:
                return self._json({"error": "outside the workspace"}, 403)
            except FileNotFoundError as e:
                return self._json({"error": f"not found: {e}"}, 404)
            except (ValueError, json.JSONDecodeError) as e:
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
