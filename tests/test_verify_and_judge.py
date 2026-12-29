import http.client
import json
import sys
import threading

import pytest

from hayula.agent import VerifiedAgent, make_agent
from hayula.cli import main as cli_main
from hayula.dashboard.server import Dashboard, build_server
from hayula.judge import build_judge_config, parse_judge_verdict
from hayula.providers import ModelResponse
from hayula.safety import Approver
from hayula.trace import Tracer, read_events
from hayula.verify import (
    VerificationLedger,
    compute_covers_hash,
    evaluate_finish_gate,
    render_report_html,
    write_handoff,
    write_report,
)
from tests.conftest import FakeProvider, call, final, tool_turn


def test_ledger_lifecycle_staleness_and_tamper_detection(tmp_path):
    ws = tmp_path / "proj"
    ws.mkdir()
    src = ws / "math_ops.py"
    src.write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")

    ledger = VerificationLedger(ws)
    cmd = f"{sys.executable} -c \"import math_ops; assert math_ops.add(2, 3) == 5\""
    row = ledger.add("add_ok", "add(2, 3) equals 5", "math_ops.py", cmd)
    assert row.status == "unchecked"
    assert ledger.status()["counts"]["unchecked"] == 1

    # Running green without red proof -> unproven
    res = ledger.run("add_ok")
    assert res["passed"] and res["live_state"] == "unproven"
    assert (ws / ".hayula" / "evidence" / "add_ok.txt").is_file()

    # Recording a red proof that passed must be rejected
    with pytest.raises(ValueError):
        ledger.record_red("add_ok", "all good", exit_code=0)

    # Planted defect command fails non-zero -> records red proof -> row holds!
    bad_cmd = f"{sys.executable} -c \"assert False, 'planted bug'\""
    red = ledger.run_red("add_ok", command=bad_cmd, note="flipped operator")
    assert red["ok"] and red["exit_code"] != 0
    assert ledger.status()["rows"][0]["live_state"] == "holds"
    assert ledger.status()["all_hold"] is True

    # Editing covered file immediately marks row stale
    src.write_text("def add(a, b):\n    return a + b + 0\n", encoding="utf-8")
    assert ledger.status()["rows"][0]["live_state"] == "stale"
    assert ledger.status()["all_hold"] is False

    # Re-running restores holds
    assert ledger.run("add_ok")["live_state"] == "holds"

    # Tampering with evidence file on disk invalidates digest -> stale
    ev_file = ws / ".hayula" / "evidence" / "add_ok.txt"
    ev_file.write_text(ev_file.read_text(encoding="utf-8") + "forged\n", encoding="utf-8")
    assert ledger.status()["rows"][0]["live_state"] == "stale"


def test_ledger_blocks_path_escape_and_respects_approver(tmp_path):
    ws = tmp_path / "proj"
    ws.mkdir()
    with pytest.raises(PermissionError):
        compute_covers_hash(ws, "../outside.py")

    ledger = VerificationLedger(ws)
    ledger.add("risky", "test approval", ".", "sudo echo hi")
    res = ledger.run("risky", approver=Approver("ask"))
    assert not res["passed"] and res["exit_code"] == 126
    assert ledger.status()["rows"][0]["live_state"] == "broken"


def test_finish_gate_and_bilingual_report_html(tmp_path):
    ws = tmp_path / "app"
    ws.mkdir()
    (ws / "a.py").write_text("x = 1\n", encoding="utf-8")
    ledger = VerificationLedger(ws)
    ledger.add("ok_check", "x is 1", "a.py", f"{sys.executable} -c \"import a; assert a.x == 1\"")
    ledger.run("ok_check")

    # require_red=True blocks unproven check
    rep_strict = evaluate_finish_gate(ws, task="Demo <script>alert(1)</script>", require_red=True)
    assert rep_strict.verdict == "blocked" and rep_strict.light == "red"
    assert any("no red proof" in b for b in rep_strict.blockers)

    # Record red proof + ship judge verdict -> green ready_to_ship
    ledger.record_red("ok_check", "AssertionError: FAIL", exit_code=1)
    rep_ok = evaluate_finish_gate(
        ws,
        task="Demo <script>alert(1)</script>",
        summary="All checks passed.",
        judge_rounds=[{"round": 1, "model": "anthropic/claude", "verdict": "ship", "summary": "Looks solid.", "findings": []}],
        models={"builder": "ollama/qwen2.5:7b", "judge": "anthropic/claude"},
        require_red=True,
    )
    assert rep_ok.verdict == "ready_to_ship" and rep_ok.light == "green"
    html_ar = render_report_html(rep_ok, lang="ar")
    assert 'dir="rtl"' in html_ar and "جاهز للشحن" in html_ar
    assert "<script>alert(1)</script>" not in html_ar  # XSS escaped
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_ar

    html_path, json_path = write_report(ws, rep_ok, lang="en")
    assert html_path.is_file() and json_path.is_file()
    assert 'dir="ltr"' in html_path.read_text(encoding="utf-8")

    # Handoff checkpoint
    ho = write_handoff(ws, task="Demo", done=["added check"], open_items=[], next_steps=["ship"])
    assert ho.is_file() and "# Hayula Handoff" in ho.read_text(encoding="utf-8")


def test_parse_judge_verdict_fails_closed_and_enforces_severity():
    bad = parse_judge_verdict("Looks good to me!", round_num=1, model="fake/judge")
    assert bad.verdict == "needs_work" and len(bad.severe_open) == 1

    inconsistent = parse_judge_verdict(
        '```json\n{"verdict": "ship", "summary": "ok", "findings": [{"id": "F1", "severity": "blocker", "issue": "SQLi", "triage": "open"}]}\n```',
        round_num=1,
        model="fake/judge",
    )
    assert inconsistent.verdict == "needs_work"


def test_verified_agent_judge_fix_loop_and_readonly_judge(cfg, isolated_home):
    ws = isolated_home["ws"]
    cfg["verify"]["enabled"] = True
    cfg["judge"].update(enabled=True, provider="anthropic", model="claude-opus-5-5", rounds=2)

    judge_cfg, self_judged = build_judge_config(cfg)
    assert not self_judged and judge_cfg["model"]["provider"] == "anthropic"

    builder_provider = FakeProvider([
        # Round 0: build file + register check + run it
        tool_turn(call("write_file", {"path": "calc.py", "content": "def double(n):\n    return n * 2\n"})),
        tool_turn(call("verify_add", {
            "id": "double_ok",
            "property": "double(4) == 8",
            "covers": "calc.py",
            "command": f"{sys.executable} -c \"import calc; assert calc.double(4) == 8\"",
        })),
        tool_turn(call("verify_run", {"id": "double_ok"})),
        final("Implemented calc.py and verified."),
        # Fix pass after judge round 1 flags a major issue
        tool_turn(call("write_file", {"path": "calc.py", "content": "def double(n: int) -> int:\n    return n * 2\n"})),
        tool_turn(call("verify_run", {"id": "double_ok"})),
        final("Added type hints and re-verified."),
    ], model="builder-1")

    judge_provider = FakeProvider([
        # Judge round 1 inspects calc.py via read_file, then returns needs_work
        tool_turn(call("read_file", {"path": "calc.py"})),
        ModelResponse(json.dumps({
            "verdict": "needs_work",
            "summary": "Missing type annotations.",
            "findings": [{"id": "F1", "severity": "major", "area": "code", "file": "calc.py", "issue": "Missing type hints", "fix": "Add int annotations", "triage": "open"}],
        })),
        # Judge round 2 reads updated file and approves ship
        tool_turn(call("read_file", {"path": "calc.py"})),
        ModelResponse(json.dumps({
            "verdict": "ship",
            "summary": "Verified calc.py and checks pass.",
            "findings": [],
        })),
    ], model="judge-1")

    agent = make_agent(cfg, provider=builder_provider, judge_provider=judge_provider, tracer=Tracer())
    assert isinstance(agent, VerifiedAgent)
    res = agent.run("Build calc.py")
    assert res.ok and res.status == "completed"
    assert "green light (ready_to_ship)" in res.result
    assert (ws / ".hayula" / "REPORT.html").is_file()
    assert (ws / ".hayula" / "judge_round_1.json").is_file()
    assert (ws / ".hayula" / "judge_round_2.json").is_file()

    # Verify the judge only received read-only tools (no write_file, edit_file, run_command)
    judge_tools = set(judge_provider.calls[0]["tools"])
    assert judge_tools <= {"read_file", "list_dir", "find_files", "search_files"}
    assert "write_file" not in judge_tools and "run_command" not in judge_tools

    ev_types = [e["type"] for e in read_events(agent.tracer.path)]
    assert "judge_start" in ev_types and "judge_result" in ev_types and "verify_finish" in ev_types


def test_verified_agent_blocks_when_judge_rejects(cfg, isolated_home):
    cfg["verify"]["enabled"] = True
    cfg["judge"].update(enabled=True, rounds=1)
    builder = FakeProvider([final("Trust me, it works.")], model="builder-1")
    judge = FakeProvider([
        ModelResponse(json.dumps({
            "verdict": "blocked",
            "summary": "No files were created.",
            "findings": [{"id": "F1", "severity": "blocker", "issue": "Missing output", "triage": "open"}],
        }))
    ], model="judge-2")
    agent = make_agent(cfg, provider=builder, judge_provider=judge, tracer=Tracer())
    res = agent.run("Create app")
    assert not res.ok and res.status == "verification_failed"
    assert "red light (blocked)" in res.result


def test_cli_verify_workflow(isolated_home, capsys):
    ws = isolated_home["ws"]
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "demo.py").write_text("VALUE = 42\n", encoding="utf-8")

    rc = cli_main([
        "verify", "add", "val42",
        "--workspace", str(ws),
        "--property", "VALUE is 42",
        "--covers", "demo.py",
        "--command", f"{sys.executable} -c \"import demo; assert demo.VALUE == 42\"",
    ])
    assert rc == 0

    assert cli_main(["verify", "status", "--workspace", str(ws)]) == 1  # unchecked -> exit 1
    assert cli_main(["verify", "run", "val42", "--workspace", str(ws), "--yes"]) == 0
    assert cli_main(["verify", "red", "val42", "--workspace", str(ws), "--yes", "--command", f"{sys.executable} -c \"raise SystemExit(1)\""]) == 0
    assert cli_main(["verify", "status", "--workspace", str(ws), "--require-red"]) == 0
    assert cli_main(["verify", "finish", "--workspace", str(ws), "--require-red", "--lang", "ar"]) == 0
    out = capsys.readouterr().out
    assert "REPORT.html" in out and (ws / ".hayula" / "REPORT.html").is_file()


def test_dashboard_verify_endpoints(isolated_home):
    ws = isolated_home["ws"]
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "m.py").write_text("X = 1\n", encoding="utf-8")
    ledger = VerificationLedger(ws)
    ledger.add("m_ok", "X is 1", "m.py", f"{sys.executable} -c \"import m; assert m.X == 1\"")
    ledger.run("m_ok")
    rep = evaluate_finish_gate(ws, task="Dash Test")
    write_report(ws, rep, lang="ar")

    app = Dashboard(token="tok")
    server = build_server(app, "127.0.0.1", 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        headers = {"Host": f"127.0.0.1:{port}", "Authorization": "Bearer tok"}
        conn.request("GET", "/api/verify", headers=headers)
        r = conn.getresponse()
        data = json.loads(r.read().decode())
        assert r.status == 200
        assert data["has_report_html"] is True
        assert data["ledger"]["total"] == 1
        assert data["latest_report"]["task"] == "Dash Test"

        conn.request("GET", "/api/verify/report", headers=headers)
        r2 = conn.getresponse()
        html_body = r2.read().decode()
        assert r2.status == 200 and "Hayula Verify" in html_body and "Dash Test" in html_body
    finally:
        server.shutdown()
        server.server_close()
