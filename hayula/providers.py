"""LLM providers with native tool calling.

The agent keeps a provider-neutral history:
  {"role": "user", "content": str}
  {"role": "assistant", "text": str, "tool_calls": [ToolCall...], "native": {provider: payload}}
  {"role": "tool_results", "results": [{"id", "name", "content", "is_error"}]}
Each provider converts it to its own wire format. `native` keeps the exact
assistant content a provider returned (e.g. Anthropic thinking blocks), which
must be sent back unchanged on later turns.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any

from hayula.config import PROVIDERS, resolve_model
from hayula.keystore import env_name, get_api_key

SDK_RETRIES = 4  # the SDKs retry rate limits, 5xx and connection errors with backoff


class ProviderError(Exception):
    pass


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "arguments": self.arguments}


@dataclass
class ModelResponse:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: str = "end_turn"  # end_turn | tool_use | max_tokens | refusal
    usage: dict = field(default_factory=dict)
    native: Any = None
    detail: str = ""  # e.g. refusal category

    def as_message(self, provider_key: str) -> dict:
        msg = {"role": "assistant", "text": self.text, "tool_calls": self.tool_calls}
        if self.native is not None:
            msg["native"] = {provider_key: self.native}
        return msg


class Provider:
    key = "base"

    def __init__(self, model: str):
        self.model = model

    @property
    def label(self) -> str:
        return f"{self.key}/{self.model}"

    def chat(self, system: str, messages: list[dict], tools: list) -> ModelResponse:
        raise NotImplementedError


def _parse_args(raw: str | dict | None) -> dict:
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        val = json.loads(raw)
        return val if isinstance(val, dict) else {"_invalid_json": raw}
    except json.JSONDecodeError:
        return {"_invalid_json": raw}


# ---------------------------------------------------------------------------
# OpenAI-compatible (OpenAI, DeepSeek, OpenRouter, Gemini, Ollama)
# ---------------------------------------------------------------------------


def to_openai_messages(system: str, messages: list[dict]) -> list[dict]:
    out: list[dict] = [{"role": "system", "content": system}] if system else []
    for m in messages:
        role = m["role"]
        if role == "user":
            out.append({"role": "user", "content": m["content"]})
        elif role == "assistant":
            msg: dict = {"role": "assistant", "content": m.get("text") or None}
            if m.get("tool_calls"):
                msg["tool_calls"] = [
                    {
                        "id": c.id,
                        "type": "function",
                        "function": {"name": c.name, "arguments": json.dumps(c.arguments, ensure_ascii=False)},
                    }
                    for c in m["tool_calls"]
                ]
            if msg["content"] is None and "tool_calls" not in msg:
                msg["content"] = ""
            out.append(msg)
        elif role == "tool_results":
            for r in m["results"]:
                content = r["content"] if not r.get("is_error") else f"ERROR: {r['content']}"
                out.append({"role": "tool", "tool_call_id": r["id"], "content": content})
    return out


def to_openai_tools(tools: list) -> list[dict]:
    return [
        {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}}
        for t in tools
    ]


_THINK = re.compile(r"<think>.*?</think>\s*", re.DOTALL)


def strip_thinking(text: str) -> str:
    """Drop <think>…</think> blocks that local reasoning models (Qwen, DeepSeek) put inside the reply."""
    return _THINK.sub("", text) if "<think>" in text else text


def request_timeout(provider: str, cfg: dict) -> float:
    """Seconds to wait for one model reply: model.timeout, else 30 min for local servers (models may
    load on demand and write slowly) and 5 min for cloud APIs."""
    configured = cfg.get("model", {}).get("timeout")
    if configured:
        return float(configured)
    return 1800.0 if PROVIDERS.get(provider, {}).get("local") else 300.0


class OpenAICompatProvider(Provider):
    def __init__(self, key: str, model: str, api_key: str | None, base_url: str | None, cfg: dict):
        super().__init__(model)
        from openai import OpenAI

        self.key = key
        self.cfg = cfg
        self.client = OpenAI(api_key=api_key or "not-needed", base_url=base_url, max_retries=SDK_RETRIES,
                             timeout=request_timeout(key, cfg))

    def chat(self, system, messages, tools):
        import openai

        mcfg = self.cfg.get("model", {})
        params: dict = {"model": self.model, "messages": to_openai_messages(system, messages)}
        if tools:
            params["tools"] = to_openai_tools(tools)
        max_tokens = int(mcfg.get("max_tokens") or 16000)
        # OpenAI's newer models only accept max_completion_tokens; compatible servers expect max_tokens.
        params["max_completion_tokens" if self.key == "openai" else "max_tokens"] = max_tokens
        if mcfg.get("temperature") is not None:
            params["temperature"] = float(mcfg["temperature"])
        try:
            resp = self.client.chat.completions.create(**params)
        except openai.APIError as e:
            raise ProviderError(f"{self.label}: {e}") from e
        if not resp.choices:
            raise ProviderError(f"{self.label}: empty response")
        choice = resp.choices[0]
        msg = choice.message
        calls = [
            ToolCall(tc.id or f"call_{i}", tc.function.name, _parse_args(tc.function.arguments))
            for i, tc in enumerate(msg.tool_calls or [])
            if getattr(tc, "function", None)
        ]
        stop = {"length": "max_tokens", "tool_calls": "tool_use", "content_filter": "refusal"}.get(
            choice.finish_reason or "", "tool_use" if calls else "end_turn"
        )
        usage = {}
        if resp.usage:
            usage = {"input_tokens": resp.usage.prompt_tokens, "output_tokens": resp.usage.completion_tokens}
        return ModelResponse(text=strip_thinking(msg.content or ""), tool_calls=calls, stop_reason=stop, usage=usage)


# ---------------------------------------------------------------------------
# Anthropic (native Messages API)
# ---------------------------------------------------------------------------

# Models that accept the server-side refusal fallback (beta).
_FALLBACK_MODELS = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


def to_anthropic_messages(messages: list[dict]) -> list[dict]:
    out: list[dict] = []
    for m in messages:
        role = m["role"]
        if role == "user":
            out.append({"role": "user", "content": m["content"]})
        elif role == "assistant":
            native = (m.get("native") or {}).get("anthropic")
            if native is not None:
                content = native
            else:  # produced by another provider (fallback) — rebuild from neutral fields
                content = []
                if m.get("text"):
                    content.append({"type": "text", "text": m["text"]})
                for c in m.get("tool_calls") or []:
                    content.append({"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments})
                if not content:
                    content = [{"type": "text", "text": "(no content)"}]
            out.append({"role": "assistant", "content": content})
        elif role == "tool_results":
            # All results for one assistant turn go in a single user message.
            out.append(
                {
                    "role": "user",
                    "content": [
                        {"type": "tool_result", "tool_use_id": r["id"], "content": r["content"] or "(empty)",
                         **({"is_error": True} if r.get("is_error") else {})}
                        for r in m["results"]
                    ],
                }
            )
    return _merge_user_turns(out)


def _merge_user_turns(out: list[dict]) -> list[dict]:
    """Join back-to-back user messages (a tool result followed by the next interactive prompt)."""
    merged: list[dict] = []
    for m in out:
        if merged and m["role"] == "user" and merged[-1]["role"] == "user":
            prev = merged[-1]
            blocks = prev["content"] if isinstance(prev["content"], list) else [{"type": "text", "text": prev["content"]}]
            extra = m["content"] if isinstance(m["content"], list) else [{"type": "text", "text": m["content"]}]
            prev["content"] = blocks + extra
        else:
            merged.append(m)
    return merged


def to_anthropic_tools(tools: list) -> list[dict]:
    return [{"name": t.name, "description": t.description, "input_schema": t.parameters} for t in tools]


class AnthropicProvider(Provider):
    key = "anthropic"

    def __init__(self, model: str, api_key: str | None, cfg: dict):
        super().__init__(model)
        import anthropic

        self.cfg = cfg
        base_url = cfg.get("model", {}).get("base_url")
        # With no key, the SDK falls back to ANTHROPIC_AUTH_TOKEN or an `ant auth login` profile.
        kwargs: dict = {"max_retries": SDK_RETRIES, "timeout": 600}
        if api_key:
            kwargs["api_key"] = api_key
        if base_url:
            kwargs["base_url"] = base_url
        self.client = anthropic.Anthropic(**kwargs)

    def chat(self, system, messages, tools):
        import anthropic

        mcfg = self.cfg.get("model", {})
        params: dict = {
            "model": self.model,
            "max_tokens": int(mcfg.get("max_tokens") or 16000),
            "messages": to_anthropic_messages(messages),
        }
        if system:
            params["system"] = system
        if tools:
            params["tools"] = to_anthropic_tools(tools)
        if mcfg.get("effort"):
            params["output_config"] = {"effort": mcfg["effort"]}
        # temperature is deliberately not sent: current Claude models reject sampling parameters.
        use_fallbacks = mcfg.get("refusal_fallbacks", True) and self.model in _FALLBACK_MODELS
        try:
            if use_fallbacks:
                resp = self.client.beta.messages.create(betas=[_FALLBACK_BETA], fallbacks="default", **params)
            else:
                resp = self.client.messages.create(**params)
        except anthropic.APIError as e:
            raise ProviderError(f"{self.label}: {e}") from e

        text_parts, calls = [], []
        for block in resp.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                calls.append(ToolCall(block.id, block.name, dict(block.input or {})))
        native = [b.model_dump(mode="json", exclude_none=True) for b in resp.content]
        stop = resp.stop_reason or "end_turn"
        detail = ""
        if stop == "refusal":
            sd = getattr(resp, "stop_details", None)
            detail = getattr(sd, "category", None) or ""
        usage = {}
        if resp.usage:
            usage = {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens}
        return ModelResponse("\n".join(text_parts), calls, stop, usage, native, detail)


# ---------------------------------------------------------------------------
# Fallback wrapper and factory
# ---------------------------------------------------------------------------


class FallbackProvider(Provider):
    """Uses `secondary` from the first time `primary` fails (after the SDK's own retries)."""

    def __init__(self, primary: Provider, secondary: Provider, on_switch=None):
        super().__init__(primary.model)
        self.primary, self.secondary, self.on_switch = primary, secondary, on_switch
        self.active = primary

    @property
    def key(self):  # type: ignore[override]
        return self.active.key

    @property
    def label(self):
        return self.active.label

    def chat(self, system, messages, tools):
        try:
            return self.active.chat(system, messages, tools)
        except ProviderError as e:
            if self.active is self.secondary:
                raise
            self.active = self.secondary
            self.model = self.secondary.model
            if self.on_switch:
                self.on_switch(self.secondary, e)
            return self.active.chat(system, messages, tools)


def make_provider(provider: str, model: str, cfg: dict) -> Provider:
    api_key = get_api_key(provider, cfg)
    if provider == "anthropic":
        return AnthropicProvider(model, api_key, cfg)
    env = env_name(provider)
    if env and not api_key:
        raise ProviderError(f"No API key for {provider}. Set {env} or run `hayula setup`.")
    base_url = cfg.get("model", {}).get("base_url") or PROVIDERS[provider]["base_url"]
    if provider == "ollama" and os.environ.get("OLLAMA_HOST") and not cfg.get("model", {}).get("base_url"):
        host = os.environ["OLLAMA_HOST"].rstrip("/")
        base_url = (host if host.startswith("http") else f"http://{host}") + "/v1"
    return OpenAICompatProvider(provider, model, api_key, base_url, cfg)


def build_provider(cfg: dict, on_switch=None) -> Provider:
    provider, model = resolve_model(cfg)
    primary = make_provider(provider, model, cfg)
    fb = cfg.get("model", {}).get("fallback")
    if isinstance(fb, dict) and fb.get("provider"):
        fb_provider = fb["provider"].lower()
        fb_model = fb.get("model") or PROVIDERS.get(fb_provider, {}).get("model")
        try:
            secondary = make_provider(fb_provider, fb_model,
                                      {**cfg, "model": {**cfg["model"], "base_url": fb.get("base_url"),
                                                        "timeout": fb.get("timeout")}})
            return FallbackProvider(primary, secondary, on_switch)
        except ProviderError:
            pass  # fallback not configured with a key; run without it
    return primary
