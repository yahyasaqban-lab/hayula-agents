import yaml

from hayula.config import TOOL_GROUPS, load_config, normalise, resolve_model, save_config


def test_defaults_when_no_config():
    cfg, path = load_config()
    assert path is None
    assert cfg["safety"]["approval"] == "ask"
    assert set(cfg["tools"]["enabled"]) == set(TOOL_GROUPS)


def test_provider_detected_from_env_without_config(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    cfg, _ = load_config()
    assert resolve_model(cfg) == ("anthropic", "claude-opus-5-5")


def test_flat_legacy_shape():
    out = normalise({"model": "openrouter/auto", "provider": "openrouter", "max_steps": 25})
    assert out["model"] == {"model": "openrouter/auto", "provider": "openrouter"}
    assert out["execution"]["max_iterations"] == 25


def test_wizard_shape_tools_dict_and_endpoint():
    out = normalise({
        "agent": {"name": "Y's Agent", "specialty": "developer", "system_prompt": "be good"},
        "model": {"provider": "ollama", "model": "qwen2.5:7b", "endpoint": "http://localhost:11434", "api_key": ""},
        "tools": {"terminal": True, "code_runner": True, "web_browser": False, "web_search": True},
        "behavior": {"max_tool_calls": 50},
    })
    assert "base_url" not in out["model"]  # known provider endpoint dropped
    assert out["tools"]["enabled"] == ["terminal", "code", "search", "agents", "memory"]
    assert out["execution"]["max_iterations"] == 50
    assert out["agent"]["system_prompt"] == "be good"


def test_original_nested_shape():
    out = normalise({
        "agent": {"name": "Hayula Agents", "version": "1.0.0"},
        "model": {"provider": "deepseek", "fallback": {"provider": "openrouter", "model": "openrouter/auto"},
                  "local": {"provider": "ollama"}},
        "tools": {"enabled": ["browser", "terminal", "docker"], "browser": {"engine": "playwright", "headless": True}},
        "execution": {"max_iterations": 50, "retry_on_error": True},
        "sandbox": {"enabled": False, "docker_image": "python:3.11-slim"},
    })
    assert "version" not in out["agent"]
    assert "local" not in out["model"]
    assert out["tools"]["enabled"] == ["browser", "terminal", "agents", "memory"]
    assert out["tools"]["browser"] == {"engine": "playwright"}
    assert out["sandbox"]["image"] == "python:3.11-slim"
    assert "retry_on_error" not in out["execution"]


def test_discovery_prefers_cwd_then_home(isolated_home, tmp_path):
    home = isolated_home["home"]
    home.mkdir(parents=True)
    (home / "config.yaml").write_text(yaml.safe_dump({"model": {"provider": "openai"}}))
    cfg, path = load_config()
    assert path == home / "config.yaml" and cfg["model"]["provider"] == "openai"
    (tmp_path / "config.yaml").write_text(yaml.safe_dump({"model": {"provider": "gemini"}}))
    cfg, path = load_config()
    assert path == tmp_path / "config.yaml" and cfg["model"]["provider"] == "gemini"


def test_save_config_never_writes_api_key(tmp_path):
    p = save_config({"model": {"provider": "openai", "api_key": "sk-secret"}}, tmp_path / "c.yaml")
    assert "sk-secret" not in p.read_text()
