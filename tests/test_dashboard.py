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


# ---------------------------------------------------------------------------
# Workspace files
# ---------------------------------------------------------------------------


def raw(port, method, path, data: bytes = b"", token=TOKEN, ctype="application/octet-stream", headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Host": f"127.0.0.1:{port}", "Content-Type": ctype, "Content-Length": str(len(data))}
    if token:
        h["Authorization"] = f"Bearer {token}"
    h.update(headers or {})
    c.request(method, path, body=data, headers=h)
    r = c.getresponse()
    return r.status, r.read(), dict(r.getheaders())


def test_upload_list_download_roundtrip(dash, isolated_home):
    from urllib.parse import quote

    _, port, _ = dash
    content = "تقرير المبيعات\n".encode() + bytes(range(256)) * 5000  # ~1.3 MB, binary
    name = quote("تقرير 2026.pdf")
    status, body, _ = raw(port, "POST", f"/api/files/upload?name={name}&path=docs", content)
    assert status == 200, body
    assert json.loads(body)["path"] == "docs/تقرير 2026.pdf"
    assert (isolated_home["ws"] / "docs" / "تقرير 2026.pdf").read_bytes() == content

    listing = json.loads(req(port, "GET", "/api/files")[1])
    assert {"name": "docs", "dir": True} == {k: listing["entries"][0][k] for k in ("name", "dir")}
    sub = json.loads(req(port, "GET", "/api/files?path=docs")[1])
    assert sub["path"] == "docs" and sub["entries"][0]["size"] == len(content)

    status, body, headers = raw(port, "GET", f"/api/files/download?path=docs/{name}")
    assert status == 200 and body == content
    assert headers["Content-Type"] == "application/octet-stream"
    assert "attachment" in headers["Content-Disposition"] and "UTF-8''" in headers["Content-Disposition"]
    assert not list((isolated_home["ws"] / "docs").glob(".hayula-upload-*"))  # temp file cleaned up


def test_upload_does_not_overwrite_unless_asked(dash, isolated_home):
    _, port, _ = dash
    assert raw(port, "POST", "/api/files/upload?name=a.txt", b"one")[0] == 200
    status, body, _ = raw(port, "POST", "/api/files/upload?name=a.txt", b"two")
    assert status == 409 and json.loads(body)["path"] == "a.txt"
    assert (isolated_home["ws"] / "a.txt").read_bytes() == b"one"
    assert raw(port, "POST", "/api/files/upload?name=a.txt&overwrite=1", b"two")[0] == 200
    assert (isolated_home["ws"] / "a.txt").read_bytes() == b"two"


def test_files_stay_inside_the_workspace(dash, isolated_home, tmp_path):
    app, port, _ = dash
    (tmp_path / "secret.txt").write_text("s3cret")
    for q in ("../secret.txt", str(tmp_path / "secret.txt"), "%2E%2E/secret.txt"):
        status, body, _ = raw(port, "GET", f"/api/files/download?path={q}")
        assert status in (403, 404) and b"s3cret" not in body
    assert req(port, "GET", "/api/files?path=..")[0] == 403
    assert raw(port, "POST", "/api/files/upload?path=..&name=x.txt", b"x")[0] == 403
    status, body, _ = raw(port, "POST", "/api/files/upload?name=../../escape.txt", b"x")
    assert status == 200 and json.loads(body)["path"] == "escape.txt"  # folders stripped from the name
    assert not (tmp_path / "escape.txt").exists()
    # the dashboard stays in the workspace even when the agent may leave it
    cfg_path = hayula_home() / "config.yaml"
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(yaml.safe_dump({"safety": {"allow_outside_workspace": True}}))
    assert raw(port, "GET", f"/api/files/download?path={tmp_path / 'secret.txt'}")[0] == 403


def test_upload_rejects_bad_requests(dash):
    _, port, _ = dash
    assert raw(port, "POST", "/api/files/upload?name=a.txt", b"x", token=None)[0] == 401
    assert raw(port, "POST", "/api/files/upload?name=a.txt", b"x", ctype="application/json")[0] == 415
    assert raw(port, "POST", "/api/files/upload?name=CON", b"x")[0] == 400
    assert raw(port, "POST", "/api/files/upload?name=", b"x")[0] == 400
    big = {"Content-Length": str(300 * 1024 * 1024)}
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.putrequest("POST", "/api/files/upload?name=big.bin", skip_host=True)
    for k, v in {"Host": f"127.0.0.1:{port}", "Authorization": f"Bearer {TOKEN}",
                 "Content-Type": "application/octet-stream", **big}.items():
        c.putheader(k, v)
    c.endheaders()
    assert c.getresponse().status == 413  # refused before reading the body
    assert raw(port, "GET", "/api/files/download?path=nope.txt")[0] == 404


def test_skills_endpoints(dash, isolated_home):
    _, port, _ = dash
    data = json.loads(req(port, "GET", "/api/skills")[1])
    assert data["enabled"] and {"deep-research", "diagrams", "skill-creator"} <= {s["name"] for s in data["skills"]}
    one = json.loads(req(port, "GET", "/api/skills/deep-research")[1])
    assert one["source"] == "built-in" and one["instructions"].startswith("# Deep research")
    assert req(port, "GET", "/api/skills/missing")[0] == 404
    assert req(port, "GET", "/api/skills", token=None)[0] == 401


def test_upload_can_pick_a_free_name(dash, isolated_home):
    _, port, _ = dash
    assert raw(port, "POST", "/api/files/upload?name=data.csv", b"1")[0] == 200
    for expected in ("data (2).csv", "data (3).csv"):
        status, body, _ = raw(port, "POST", "/api/files/upload?name=data.csv&rename=1", b"2")
        assert status == 200 and json.loads(body)["path"] == expected
    assert (isolated_home["ws"] / "data.csv").read_bytes() == b"1"
    assert raw(port, "GET", "/favicon.ico", token=None)[0] == 204
