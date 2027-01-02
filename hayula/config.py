"""Configuration loading.

One canonical, nested config shape. Older shapes (the flat `config/default.yaml`,
the setup-wizard output, the original nested file) are normalised into it so
existing installs keep working.
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

import yaml

PROVIDERS: dict[str, dict[str, Any]] = {
    "anthropic": {"model": "claude-opus-5-5", "env": "ANTHROPIC_API_KEY", "base_url": None},
    "openai": {"model": "gpt-6-luna", "env": "OPENAI_API_KEY", "base_url": None},
    "deepseek": {"model": "deepseek-chat", "env": "DEEPSEEK_API_KEY", "base_url": "https://api.deepseek.com/v1"},
    "openrouter": {"model": "openrouter/auto", "env": "OPENROUTER_API_KEY", "base_url": "https://openrouter.ai/api/v1"},
    "gemini": {
        "model": "gemini-3.8-flash",
        "env": "GEMINI_API_KEY",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
    },
    "ollama": {"model": "qwen2.5:7b", "env": None, "base_url": "http://localhost:11434/v1", "local": True},
    "uta": {"model": "auto", "env": None, "base_url": "http://localhost:8765/v1", "local": True},
    "omlx": {"model": "qwen4-oq4e-mtp", "env": "OMLX_API_KEY", "base_url": "http://localhost:8000/v1", "local": True},
}

TOOL_GROUPS = ("search", "browser", "terminal", "filesystem", "code", "agents", "memory")

# Legacy tool names seen in older configs -> canonical group.
_TOOL_ALIASES = {
    "search": "search",
    "web_search": "search",
    "browser": "browser",
    "web_browser": "browser",
    "browse": "browser",
    "terminal": "terminal",
    "shell": "terminal",
    "filesystem": "filesystem",
    "files": "filesystem",
    "code": "code",
    "code_runner": "code",
    "python": "code",
    "agent": "agents",
    "agents": "agents",
    "sub_agent": "agents",
    "memory": "memory",
}

DEFAULTS: dict[str, Any] = {
    "agent": {
        "name": "Hayula Agents",
        "system_prompt": "",
        # auto: answer in the user's language. ar: always Arabic. en: always English.
        "language": "auto",
    },
    "model": {
        "provider": "deepseek",
        "model": None,  # None -> provider default
        "base_url": None,
        "temperature": None,  # None -> not sent (several current models reject it)
        "max_tokens": 16000,
        "effort": None,  # Anthropic only: low | medium | high | xhigh | max
        "refusal_fallbacks": True,  # Anthropic only: server-side fallback on refusals
        "fallback": None,  # {"provider": ..., "model": ...}
    },
    "tools": {
        "enabled": list(TOOL_GROUPS),
        "browser": {"engine": "auto"},  # auto | requests | playwright
        "search": {"provider": "duckduckgo", "max_results": 5},  # duckduckgo | brave
    },
    "execution": {
        "max_iterations": 50,
        "timeout_minutes": 30,
        "workspace": None,  # None -> $HAYULA_OUTPUT or ~/hayula-output
        "compact_at_chars": 150_000,
        "max_parallel_agents": 4,
    },
    "safety": {
        # ask: prompt before risky commands. always: prompt before every command.
        # never: run everything without asking.
        "approval": "ask",
        "allow_outside_workspace": False,
    },
    "sandbox": {
        "enabled": False,
        "image": "python:3.12-slim",
        "memory_limit": "2g",
        "network": "bridge",  # bridge | none
    },
    "memory": {"enabled": True, "path": None, "project": "default", "auto_recall": 5},
    "mcp": {"servers": {}},
    "skills": {"enabled": True, "paths": [], "disabled": []},  # see hayula/skills.py
    "ui": {"language": None},  # None -> from $HAYULA_LANG / $LANG
}


def hayula_home() -> Path:
    return Path(os.environ.get("HAYULA_HOME", Path.home() / "hayula-agents")).expanduser()


def default_workspace() -> Path:
    return Path(os.environ.get("HAYULA_OUTPUT", Path.home() / "hayula-output")).expanduser()


def config_candidates(explicit: str | os.PathLike | None = None) -> list[Path]:
    if explicit:
        return [Path(explicit).expanduser()]
    out: list[Path] = []
    if os.environ.get("HAYULA_CONFIG"):
        out.append(Path(os.environ["HAYULA_CONFIG"]).expanduser())
    out += [
        Path.cwd() / "config.yaml",
        hayula_home() / "config.yaml",
        hayula_home() / "config.json",
    ]
    return out


def find_config(explicit: str | os.PathLike | None = None) -> Path | None:
    for p in config_candidates(explicit):
        if p.is_file():
            return p
    if explicit:
        raise FileNotFoundError(f"Config file not found: {explicit}")
    return None


def _read(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    data = json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a mapping at the top level")
    return data


def _deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _normalise_tools(tools: Any) -> list[str] | None:
    """Map any legacy tools value to a list of canonical groups (None = keep default)."""
    names: list[str]
    if isinstance(tools, dict):
        if "enabled" in tools:
            names = list(tools["enabled"] or [])
        else:  # wizard shape: {terminal: true, web_browser: false}
            flags = {k: v for k, v in tools.items() if isinstance(v, bool)}
            if not flags:
                return None
            names = [k for k, v in flags.items() if v]
    elif isinstance(tools, list):
        names = tools
    else:
        return None
    groups = []
    for n in names:
        g = _TOOL_ALIASES.get(str(n).lower())
        if g and g not in groups:
            groups.append(g)
    return groups


def _predates_v3_tools(tools: Any) -> bool:
    """True for tool settings written before 3.0, when sub-agents and memory were always on.

    Those are the old wizard's {terminal: true, ...} flags, a bare list, and the
    v1 agent_config.yaml list (which always named "docker"). A `tools.enabled`
    list written by 3.x is used exactly as written, so leaving out "memory" or
    "agents" turns them off.
    """
    if isinstance(tools, list):
        return True
    if not isinstance(tools, dict):
        return False
    if "enabled" not in tools:
        return True
    return "docker" in [str(n).lower() for n in (tools["enabled"] or [])]


def normalise(raw: dict) -> dict:
    """Turn any supported config shape into the canonical shape (without defaults)."""
    raw = copy.deepcopy(raw or {})
    out: dict[str, Any] = {}

    # Flat legacy shape: model: "name", provider: "x", max_steps: N
    model = raw.pop("model", None)
    if isinstance(model, str):
        model = {"model": model}
    model = dict(model or {})
    if "provider" in raw:
        model.setdefault("provider", raw.pop("provider"))
    if "endpoint" in model:
        # Wizard wrote provider endpoints; only keep a custom one for OpenAI-compatible use.
        endpoint = model.pop("endpoint")
        prov = PROVIDERS.get(model.get("provider", ""), {})
        known = {prov.get("base_url"), "https://api.openai.com/v1", "https://api.anthropic.com/v1",
                 "http://localhost:11434", "https://generativelanguage.googleapis.com/v1beta"}
        if endpoint and endpoint not in known:
            model.setdefault("base_url", endpoint)
    if "local" in model:
        model.pop("local")  # old "local model" block; use provider: ollama instead
    fb = model.get("fallback")
    if isinstance(fb, dict) and not fb.get("provider"):
        model["fallback"] = None
    if model:
        out["model"] = model

    execution = dict(raw.pop("execution", None) or {})
    if "max_steps" in raw:
        execution.setdefault("max_iterations", raw.pop("max_steps"))
    behavior = raw.pop("behavior", None) or {}
    if "max_tool_calls" in behavior:
        execution.setdefault("max_iterations", behavior["max_tool_calls"])
    for legacy in ("retry_on_error", "max_retries"):
        execution.pop(legacy, None)
    if execution:
        out["execution"] = execution

    if "tools" in raw:
        tools_raw = raw.pop("tools")
        tools: dict[str, Any] = {}
        if isinstance(tools_raw, dict):
            for key in ("browser", "search"):
                if isinstance(tools_raw.get(key), dict):
                    tools[key] = {k: v for k, v in tools_raw[key].items() if k in ("engine", "provider", "max_results")}
        groups = _normalise_tools(tools_raw)
        if groups is not None:
            if _predates_v3_tools(tools_raw):
                # Before 3.0, sub-agents and memory weren't tools: they were always on.
                for g in ("agents", "memory"):
                    if g not in groups:
                        groups.append(g)
            tools["enabled"] = groups
        if tools:
            out["tools"] = tools

    sandbox = raw.pop("sandbox", None)
    if isinstance(sandbox, dict):
        sandbox = dict(sandbox)
        if "docker_image" in sandbox:
            sandbox.setdefault("image", sandbox.pop("docker_image"))
        out["sandbox"] = sandbox

    agent = raw.pop("agent", None)
    if isinstance(agent, dict):
        agent = {k: v for k, v in agent.items() if k not in ("version", "description")}
        out["agent"] = agent

    for key in ("safety", "memory", "mcp", "ui"):
        if isinstance(raw.get(key), dict):
            out[key] = raw.pop(key)
    return out


def load_config(path: str | os.PathLike | None = None) -> tuple[dict, Path | None]:
    """Return (config, path it came from). Missing config -> defaults, None."""
    found = find_config(path)
    user = normalise(_read(found)) if found else {}
    cfg = _deep_merge(DEFAULTS, user)
    if not found:
        detected = detect_provider_from_env()
        if detected:
            cfg["model"]["provider"] = detected
    return cfg, found


def detect_provider_from_env() -> str | None:
    for name in ("anthropic", "openai", "deepseek", "openrouter", "gemini"):
        env = PROVIDERS[name]["env"]
        if env and os.environ.get(env):
            return name
    return None


def resolve_model(cfg: dict) -> tuple[str, str]:
    provider = (cfg["model"].get("provider") or "deepseek").lower()
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider {provider!r}. Choose one of: {', '.join(PROVIDERS)}")
    return provider, cfg["model"].get("model") or PROVIDERS[provider]["model"]


def workspace_path(cfg: dict) -> Path:
    ws = cfg.get("execution", {}).get("workspace")
    return Path(ws).expanduser() if ws else default_workspace()


def save_config(cfg: dict, path: Path | None = None) -> Path:
    """Write a config file. API keys are never written here (see hayula.keystore)."""
    path = path or hayula_home() / "config.yaml"
    clean = copy.deepcopy(cfg)
    clean.get("model", {}).pop("api_key", None)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(clean, f, allow_unicode=True, sort_keys=False)
    return path


def read_raw(path: Path) -> dict:
    return _read(path)
