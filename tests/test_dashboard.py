import http.client
import json
import threading
import time

import pytest
import yaml

from hayula.agent import Agent
from hayula.config import hayula_home
from hayula.dashboard.server import Dashboard, build_server
from hayula.keystore import get_api_key
from tests.conftest import FakeProvider, call, final, tool_turn

TOKEN = "test-token"


@pytest.fixture
def dash():
    scripts = {"next": None}

    def factory(cfg, plan=False, **kw):
        return Agent(cfg, provider=FakeProvider(scripts["next"]), **kw)

    app = Dashboard(agent_factory=factory, token=TOKEN)
    server = build_server(app, "127.0.0.1", 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    yield app, port, scripts
    server.shutdown()
    server.server_close()


def req(port, method, path, body=None, token=TOKEN, host=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Host": host or f"127.0.0.1:{port}"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    if body is not None:
        h["Content-Type"] = "application/json"
    h.update(headers or {})
    c.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
    r = c.getresponse()
    data = r.read().decode()
    return r.status, data, dict(r.getheaders())


def test_requires_token(dash):
    _, port, _ = dash
    assert req(port, "GET", "/api/status", token=None)[0] == 401
    assert req(port, "GET", "/api/status", token="wrong")[0] == 401
    assert req(port, "GET", "/api/status")[0] == 200


def test_rejects_foreign_host_and_origin(dash):
    _, port, _ = dash
    assert req(port, "GET", "/api/status", host="evil.example:5050")[0] == 403  # DNS rebinding
    assert req(port, "GET", "/", host="evil.example")[0] == 403
    status, _, _ = req(port, "POST", "/api/runs", {"task": "x"}, headers={"Origin": "https://evil.example"})
    assert status == 403


def test_no_cors_and_security_headers(dash):
    _, port, _ = dash
    status, body, headers = req(port, "GET", "/")
    assert status == 200 and "Hayula Agents" in body
    assert "Access-Control-Allow-Origin" not in headers
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]


def test_no_shell_endpoint_and_no_file_serving(dash):
    _, port, _ = dash
    assert req(port, "POST", "/api/shell", {"cmd": "id"})[0] == 404
    assert req(port, "POST", "/api/update", {})[0] == 404
    for path in ("/config.yaml", "/../../etc/passwd", "/secrets.env", "/server.py"):
        assert req(port, "GET", path)[0] == 404


def test_config_is_redacted_and_key_is_write_only(dash):
    _, port, _ = dash
    status, body, _ = req(port, "POST", "/api/config", {"provider": "openai", "api_key": "sk-live-123", "approval": "always"})
    assert status == 200, body
    cfg_file = hayula_home() / "config.yaml"
    assert "sk-live-123" not in cfg_file.read_text()
    assert yaml.safe_load(cfg_file.read_text())["safety"]["approval"] == "always"
    assert get_api_key("openai") == "sk-live-123"
    status, body, _ = req(port, "GET", "/api/config")
    assert "sk-live-123" not in body and json.loads(body)["has_api_key"] is True
    assert req(port, "POST", "/api/config", {"provider": "evil"})[0] == 400


def _events(port, run_id):
    status, body, _ = req(port, "GET", f"/api/runs/{run_id}/events")
    assert status == 200
    return [json.loads(line) for line in body.splitlines() if line.strip()]


def test_run_streams_events(dash):
    _, port, scripts = dash
    scripts["next"] = [tool_turn(call("write_file", {"path": "o.txt", "content": "hi"})), final("written")]
    status, body, _ = req(port, "POST", "/api/runs", {"task": "write o.txt"})
    run_id = json.loads(body)["run_id"]
    events = _events(port, run_id)
    assert events[-1]["type"] == "run_end" and events[-1]["status"] == "completed"
    runs = json.loads(req(port, "GET", "/api/runs")[1])["runs"]
    assert runs[0]["run_id"] == run_id and runs[0]["task"] == "write o.txt"
    assert req(port, "GET", "/api/runs/..%2f..%2fx/events")[0] == 400


def test_approval_round_trip(dash, isolated_home):
    app, port, scripts = dash
    (hayula_home()).mkdir(parents=True, exist_ok=True)
    (hayula_home() / "config.yaml").write_text(yaml.safe_dump({"safety": {"approval": "always"}}))
    scripts["next"] = [tool_turn(call("run_command", {"command": "echo approved-run"})), final("ok")]
    run_id = json.loads(req(port, "POST", "/api/runs", {"task": "echo"})[1])["run_id"]
    live = app.runs[run_id]
    for _ in range(100):
        if live.approver.pending:
            break
        time.sleep(0.05)
    req_id = next(iter(live.approver.pending))
    assert req(port, "POST", f"/api/runs/{run_id}/approvals/{req_id}", {"approve": True})[0] == 200
    events = _events(port, run_id)
    result = next(e for e in events if e["type"] == "tool_result")
    assert result["ok"] and "approved-run" in result["output"]
    assert any(e["type"] == "approval_decision" and e["approved"] for e in events)
