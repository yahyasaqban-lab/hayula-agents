import json
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from hayula.agent import Agent
from hayula.browser import BrowserError, PlaywrightSession, playwright_available, validate_url
from hayula.safety import AllowAll, TerminalApprover
from hayula.tools import ToolContext, Workspace, build_tools
from hayula.trace import Tracer
from tests.conftest import FakeProvider, call, final, tool_turn

_TEST_HTML = """<!doctype html>
<html>
<head><title>Hayula Browser Test</title></head>
<body>
  <h1>Playwright Runtime Demo</h1>
  <form onsubmit="event.preventDefault(); document.getElementById('out').innerText = 'Hello ' + document.getElementById('name').value;">
    <input id="name" data-testid="name-input" placeholder="Your name" />
    <button id="go" data-testid="submit-btn" type="submit">Greet</button>
  </form>
  <p id="out">Waiting</p>
</body>
</html>
"""


@pytest.fixture
def local_server():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = _TEST_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            return

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield f"http://127.0.0.1:{port}/"
    finally:
        srv.shutdown()
        srv.server_close()


def _tools(cfg, approver=None):
    ctx = ToolContext(
        config=cfg,
        workspace=Workspace(cfg["execution"]["workspace"]),
        approver=approver or AllowAll(),
    )
    return ctx, {t.name: t for t in build_tools(ctx)}


def test_validate_url_blocks_non_http():
    assert validate_url("https://example.com/a") == "https://example.com/a"
    for bad in ("file:///etc/passwd", "javascript:alert(1)", "ftp://example.com", "not-a-url"):
        with pytest.raises(BrowserError):
            validate_url(bad)


def test_browser_action_registered_and_respects_requests_mode(cfg):
    _, tools = _tools(cfg)
    assert "browser_action" in tools

    cfg["tools"]["browser"]["engine"] = "requests"
    _, tools_req = _tools(cfg)
    r = tools_req["browser_action"].run({"action": "status"})
    assert not r.ok and "requests" in r.output


def test_browser_eval_js_requires_approval(cfg):
    _, tools = _tools(cfg, approver=TerminalApprover("ask", interactive=False))
    r = tools["browser_action"].run({"action": "eval_js", "script": "document.title"})
    assert not r.ok and "Not run" in r.output


def test_browser_screenshot_blocks_path_traversal(cfg, tmp_path):
    _, tools = _tools(cfg)
    r = tools["browser_action"].run({"action": "screenshot", "path": "../escape.png"})
    assert not r.ok and "outside the workspace" in r.output
    assert not (tmp_path / "escape.png").exists()


@pytest.mark.skipif(not playwright_available(), reason="playwright not installed")
def test_playwright_session_e2e_and_multithread_safety(cfg, local_server):
    ctx, tools = _tools(cfg)
    ba = tools["browser_action"]
    try:
        nav = ba.run({"action": "navigate", "url": local_server})
        assert nav.ok and "Hayula Browser Test" in nav.output and "Playwright Runtime Demo" in nav.output

        snap = ba.run({"action": "snapshot"})
        assert snap.ok
        snap_data = json.loads(snap.output)
        assert snap_data["title"] == "Hayula Browser Test"
        selectors = [el["selector"] for el in snap_data["interactive"]]
        assert '[data-testid="name-input"]' in selectors
        assert '[data-testid="submit-btn"]' in selectors

        # Execute interactive steps across separate worker threads to verify thread-affinity safety
        with ThreadPoolExecutor(max_workers=2) as ex:
            r_fill = ex.submit(ba.run, {"action": "fill", "selector": '[data-testid="name-input"]', "value": "Hayula"}).result()
            assert r_fill.ok
            r_click = ex.submit(ba.run, {"action": "click", "selector": '[data-testid="submit-btn"]'}).result()
            assert r_click.ok
            r_text = ex.submit(ba.run, {"action": "text", "selector": "#out"}).result()
            assert r_text.ok and "Hello Hayula" in r_text.output

        shot = ba.run({"action": "screenshot", "path": "shots/demo.png"})
        assert shot.ok
        shot_data = json.loads(shot.output)
        shot_file = ctx.workspace.root / "shots" / "demo.png"
        assert shot_file.is_file() and shot_data["bytes"] > 100

        ev = ba.run({"action": "eval_js", "script": "document.getElementById('out').innerText"})
        assert ev.ok and "Hello Hayula" in ev.output

        st = json.loads(ba.run({"action": "status"}).output)
        assert st["active"] is True and st["title"] == "Hayula Browser Test"
    finally:
        closed = ba.run({"action": "close"})
        assert closed.ok


@pytest.mark.skipif(not playwright_available(), reason="playwright not installed")
def test_agent_loop_drives_browser_and_cleans_up(cfg, local_server):
    agent = Agent(
        cfg,
        provider=FakeProvider([
            tool_turn(call("browser_action", {"action": "navigate", "url": local_server})),
            final("Verified the page."),
        ]),
        tracer=Tracer(),
    )
    res = agent.run("open the local test page")
    assert res.ok and res.result == "Verified the page."
    # Non-interactive Agent.run() closes persistent browser session automatically
    assert "browser_session" not in agent.ctx.extra


def test_browse_auto_falls_back_to_requests_on_browser_error(cfg, local_server, monkeypatch):
    def boom(self, action, **kwargs):
        raise BrowserError("chromium binary missing")

    monkeypatch.setattr(PlaywrightSession, "execute", boom)
    _, tools = _tools(cfg)
    r = tools["browse"].run({"url": local_server})
    assert r.ok and "Hayula Browser Test" in r.output
