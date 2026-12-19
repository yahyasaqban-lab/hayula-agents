import copy
import threading

import pytest

from hayula.config import DEFAULTS
from hayula.providers import ModelResponse, Provider, ToolCall


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Every test gets its own HAYULA_HOME / workspace and no real API keys."""
    home = tmp_path / "home"
    ws = tmp_path / "ws"
    monkeypatch.setenv("HAYULA_HOME", str(home))
    monkeypatch.setenv("HAYULA_OUTPUT", str(ws))
    for var in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "DEEPSEEK_API_KEY", "OPENROUTER_API_KEY",
                "GEMINI_API_KEY", "GOOGLE_API_KEY", "OMLX_API_KEY", "HAYULA_CONFIG", "HAYULA_LANG"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.chdir(tmp_path)
    import hayula.keystore as s

    monkeypatch.setattr(s, "_keyring", lambda: None)
    return {"home": home, "ws": ws}


@pytest.fixture
def cfg(isolated_home):
    c = copy.deepcopy(DEFAULTS)
    c["execution"]["workspace"] = str(isolated_home["ws"])
    c["safety"]["approval"] = "never"
    return c


class FakeProvider(Provider):
    """Returns scripted responses; records every request it receives."""

    key = "fake"

    def __init__(self, script, model="fake-1"):
        super().__init__(model)
        self.script = list(script)
        self.calls = []
        self._lock = threading.Lock()

    def chat(self, system, messages, tools):
        with self._lock:
            self.calls.append({"system": system, "messages": copy.deepcopy(messages), "tools": [t.name for t in tools]})
            if not self.script:
                return ModelResponse("done (script exhausted)")
            item = self.script.pop(0)
        if callable(item):
            return item(system, messages, tools)
        if isinstance(item, Exception):
            raise item
        return item


def call(name, args, id=None):
    return ToolCall(id or f"call_{name}", name, args)


def tool_turn(*calls, text=""):
    return ModelResponse(text, list(calls), "tool_use")


def final(text="All done."):
    return ModelResponse(text)
