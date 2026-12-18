import os
import stat
import sys

import pytest

from hayula import keystore as secrets
from hayula.cli import main, normalise_argv
from hayula.memory import MemoryStore


def test_memory_add_search_forget(isolated_home):
    s = MemoryStore(isolated_home["home"] / "m.db", project="p1")
    a = s.add("Yahya trades BTC on weekly timeframes", ["trading"])
    s.add("المستخدم يفضل التقارير باللغة العربية")
    assert s.search("BTC weekly")[0]["id"] == a
    assert "العربية" in s.search("التقارير")[0]["text"]
    assert MemoryStore(isolated_home["home"] / "m.db", project="other").search("BTC") == []
    assert s.forget(a) and s.search("BTC") == []
    with pytest.raises(ValueError):
        s.add("   ")


def test_secrets_file_storage(isolated_home):
    assert secrets.get_api_key("openai") is None
    where = secrets.set_api_key("openai", "sk-abc")
    assert where.endswith("secrets.env")
    assert secrets.get_api_key("openai") == "sk-abc"
    if sys.platform != "win32":
        assert stat.S_IMODE(os.stat(where).st_mode) == 0o600


def test_env_beats_file(isolated_home, monkeypatch):
    secrets.set_api_key("deepseek", "from-file")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "from-env")
    assert secrets.get_api_key("deepseek") == "from-env"


def test_legacy_config_key_still_works(capsys):
    assert secrets.get_api_key("openai", {"model": {"api_key": "legacy"}}) == "legacy"


@pytest.mark.parametrize("argv,expected", [
    (["do a thing"], ["run", "do a thing"]),
    (["--plan", "x"], ["run", "--plan", "x"]),
    (["--interactive"], ["run", "--interactive"]),
    (["--setup"], ["setup"]),
    (["dashboard", "--port", "1"], ["dashboard", "--port", "1"]),
    (["--version"], ["--version"]),
    ([], []),
])
def test_argv_back_compat(argv, expected):
    assert normalise_argv(argv) == expected


def test_cli_memory_and_runs(capsys):
    assert main(["memory", "add", "remember", "this"]) == 0
    assert main(["memory", "search", "remember"]) == 0
    assert "remember this" in capsys.readouterr().out
    assert main(["runs"]) == 0
    assert main(["runs", "../etc"]) == 2


def test_cli_run_without_key_fails_cleanly(capsys):
    assert main(["run", "--provider", "openai", "hello"]) == 2
    assert "OPENAI_API_KEY" in capsys.readouterr().err
