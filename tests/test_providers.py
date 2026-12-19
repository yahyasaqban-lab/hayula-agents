from types import SimpleNamespace

import pytest

from hayula.providers import (
    FallbackProvider,
    ModelResponse,
    ProviderError,
    ToolCall,
    build_provider,
    to_anthropic_messages,
    to_openai_messages,
)
from tests.conftest import FakeProvider

HISTORY = [
    {"role": "user", "content": "task"},
    {"role": "assistant", "text": "plan", "tool_calls": [ToolCall("t1", "read_file", {"path": "a"}),
                                                         ToolCall("t2", "list_dir", {})]},
    {"role": "tool_results", "results": [{"id": "t1", "name": "read_file", "content": "A", "is_error": False},
                                         {"id": "t2", "name": "list_dir", "content": "boom", "is_error": True}]},
]


def test_openai_conversion():
    msgs = to_openai_messages("SYS", HISTORY)
    assert msgs[0] == {"role": "system", "content": "SYS"}
    assert msgs[2]["tool_calls"][0]["function"] == {"name": "read_file", "arguments": '{"path": "a"}'}
    assert msgs[3] == {"role": "tool", "tool_call_id": "t1", "content": "A"}
    assert msgs[4]["content"].startswith("ERROR")


def test_anthropic_conversion_groups_tool_results():
    msgs = to_anthropic_messages(HISTORY)
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert [b["type"] for b in msgs[1]["content"]] == ["text", "tool_use", "tool_use"]
    results = msgs[2]["content"]
    assert len(results) == 2 and results[1]["is_error"] is True and "is_error" not in results[0]


def test_anthropic_replays_native_blocks_unchanged():
    native = [{"type": "thinking", "thinking": "", "signature": "sig"},
              {"type": "tool_use", "id": "t1", "name": "read_file", "input": {"path": "a"}}]
    hist = [{"role": "user", "content": "x"},
            {"role": "assistant", "text": "", "tool_calls": [ToolCall("t1", "read_file", {"path": "a"})],
             "native": {"anthropic": native}}]
    assert to_anthropic_messages(hist)[1]["content"] is native


def test_anthropic_provider_request_shape(cfg, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    cfg["model"].update(provider="anthropic", model="claude-opus-5-5", temperature=0.7, effort="high")
    p = build_provider(cfg)
    sent = {}

    def fake_create(**kw):
        sent.update(kw)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text="hi", model_dump=lambda **_: {"type": "text", "text": "hi"}),
                     SimpleNamespace(type="tool_use", id="tu1", name="list_dir", input={},
                                     model_dump=lambda **_: {"type": "tool_use", "id": "tu1", "name": "list_dir", "input": {}})],
            stop_reason="tool_use", usage=SimpleNamespace(input_tokens=5, output_tokens=7))

    monkeypatch.setattr(p.client.beta.messages, "create", fake_create)
    r = p.chat("SYS", [{"role": "user", "content": "go"}], [])
    assert "temperature" not in sent  # current Claude models reject sampling params
    assert sent["output_config"] == {"effort": "high"} and sent["fallbacks"] == "default"
    assert r.tool_calls[0].name == "list_dir" and r.native[1]["id"] == "tu1"


def test_openai_provider_parses_tool_calls(cfg, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    p = build_provider(cfg)
    sent = {}

    def fake_create(**kw):
        sent.update(kw)
        tc = SimpleNamespace(id="c1", function=SimpleNamespace(name="write_file", arguments='{"path": "x", "content": "y"}'))
        bad = SimpleNamespace(id="c2", function=SimpleNamespace(name="list_dir", arguments="{not json"))
        msg = SimpleNamespace(content=None, tool_calls=[tc, bad])
        return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason="tool_calls")],
                               usage=SimpleNamespace(prompt_tokens=1, completion_tokens=2))

    monkeypatch.setattr(p.client.chat.completions, "create", fake_create)
    r = p.chat("SYS", [{"role": "user", "content": "go"}], [])
    assert sent["max_tokens"] == 16000 and "temperature" not in sent
    assert r.tool_calls[0].arguments == {"path": "x", "content": "y"}
    assert "_invalid_json" in r.tool_calls[1].arguments and r.stop_reason == "tool_use"


def test_missing_key_is_a_clear_error(cfg):
    with pytest.raises(ProviderError, match="DEEPSEEK_API_KEY"):
        build_provider(cfg)


def test_fallback_switches_once():
    switched = []
    primary = FakeProvider([ProviderError("down")], model="p")
    secondary = FakeProvider([ModelResponse("from secondary"), ModelResponse("again")], model="s")
    fp = FallbackProvider(primary, secondary, on_switch=lambda new, err: switched.append(new.model))
    assert fp.chat("", [], []).text == "from secondary"
    assert fp.chat("", [], []).text == "again"
    assert switched == ["s"] and len(primary.calls) == 1


def test_anthropic_merges_tool_result_and_next_prompt():
    from hayula.providers import ToolCall, to_anthropic_messages
    out = to_anthropic_messages([
        {"role": "user", "content": "a"},
        {"role": "assistant", "text": "", "tool_calls": [ToolCall("t1", "list_dir", {})]},
        {"role": "tool_results", "results": [{"id": "t1", "name": "list_dir", "content": "x", "is_error": False}]},
        {"role": "user", "content": "b"},
    ])
    assert [m["role"] for m in out] == ["user", "assistant", "user"]
    assert out[2]["content"][0]["type"] == "tool_result" and out[2]["content"][1] == {"type": "text", "text": "b"}


def test_omlx_needs_its_key_and_uses_local_defaults(cfg, monkeypatch):
    from hayula.providers import request_timeout

    cfg["model"] = {"provider": "omlx"}
    with pytest.raises(ProviderError, match="OMLX_API_KEY"):
        build_provider(cfg)
    monkeypatch.setenv("OMLX_API_KEY", "local-key")
    p = build_provider(cfg)
    assert p.model == "qwen4-oq4e-mtp"
    assert str(p.client.base_url).rstrip("/") == "http://localhost:8000/v1"
    assert p.client.api_key == "local-key"
    assert p.client.timeout == 1800.0
    cfg["model"]["base_url"] = "http://127.0.0.1:18000/v1"  # e.g. through an SSH tunnel
    assert str(build_provider(cfg).client.base_url).rstrip("/") == "http://127.0.0.1:18000/v1"
    assert request_timeout("deepseek", {"model": {}}) == 300.0
    assert request_timeout("deepseek", {"model": {"timeout": 42}}) == 42.0


def test_thinking_blocks_are_removed(cfg, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    p = build_provider(cfg)

    def fake_create(**kw):
        msg = SimpleNamespace(content="<think>\nworking it out\n</think>\n\nThe answer is 4.", tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason="stop")], usage=None)

    monkeypatch.setattr(p.client.chat.completions, "create", fake_create)
    assert p.chat("", [{"role": "user", "content": "2+2"}], []).text == "The answer is 4."


def test_fallback_can_use_its_own_server(cfg, monkeypatch):
    monkeypatch.setenv("OMLX_API_KEY", "k")
    cfg["model"] = {"provider": "omlx", "base_url": "http://127.0.0.1:18000/v1",
                    "fallback": {"provider": "ollama", "model": "qwen4:35b-a3b", "base_url": "http://127.0.0.1:11435/v1"}}
    p = build_provider(cfg)
    assert isinstance(p, FallbackProvider)
    assert str(p.secondary.client.base_url).rstrip("/") == "http://127.0.0.1:11435/v1"
    cfg["model"]["fallback"] = {"provider": "ollama"}
    assert str(build_provider(cfg).secondary.client.base_url).rstrip("/") == "http://localhost:11434/v1"
