import sys
import textwrap

import pytest

pytest.importorskip("mcp")

from hayula.mcp_client import MCPManager  # noqa: E402
from hayula.safety import AllowAll, TerminalApprover  # noqa: E402

SERVER = textwrap.dedent(
    """
    from mcp.server import MCPServer

    app = MCPServer("calc")

    @app.tool()
    def add(a: int, b: int) -> int:
        \"\"\"Add two numbers.\"\"\"
        return a + b

    @app.tool()
    def fail() -> str:
        \"\"\"Always fails.\"\"\"
        raise ValueError("nope")

    app.run("stdio")
    """
)


@pytest.fixture
def manager(tmp_path):
    script = tmp_path / "calc_server.py"
    script.write_text(SERVER)
    m = MCPManager({"calc": {"command": sys.executable, "args": [str(script)]}})
    yield m
    m.close()


def test_mcp_tools_listed_and_called(manager):
    assert not manager.errors, manager.errors
    tools = {t.name: t for t in manager.tools(AllowAll())}
    assert {"mcp_calc_add", "mcp_calc_fail"} <= set(tools)
    assert "a" in tools["mcp_calc_add"].parameters["properties"]
    r = tools["mcp_calc_add"].run({"a": 2, "b": 40})
    assert r.ok and "42" in r.output
    assert not tools["mcp_calc_fail"].run({}).ok


def test_mcp_calls_follow_always_policy(manager):
    tools = {t.name: t for t in manager.tools(TerminalApprover("always", interactive=False))}
    r = tools["mcp_calc_add"].run({"a": 1, "b": 1})
    assert not r.ok and "Not run" in r.output


def test_bad_server_reported_not_raised(tmp_path):
    m = MCPManager({"broken": {"command": sys.executable, "args": ["-c", "raise SystemExit(1)"]}})
    try:
        assert "broken" in m.errors
        assert m.tools(AllowAll()) == []
    finally:
        m.close()
