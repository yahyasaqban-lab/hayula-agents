"""MCP client: expose tools from configured MCP servers to the agent.

Config:
    mcp:
      servers:
        files:
          command: npx
          args: ["-y", "@modelcontextprotocol/server-filesystem", "~/hayula-output"]
          env: {}
        remote:
          url: https://example.com/mcp

MCP calls follow safety.approval: they are confirmed one by one only under 'always'.

Requires the optional `mcp` package:  pip install "hayula-agents[mcp]"
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import threading
from concurrent.futures import Future
from typing import Any

from hayula.tools import Tool, ToolResult

_NAME_OK = re.compile(r"[^a-zA-Z0-9_-]")


def _tool_name(server: str, tool: str) -> str:
    return _NAME_OK.sub("_", f"mcp_{server}_{tool}")[:64]


def _attr(obj: Any, *names: str, default=None):
    for n in names:  # MCP SDK 2.x uses snake_case; 1.x used camelCase
        if hasattr(obj, n):
            return getattr(obj, n)
    return default


class MCPManager:
    def __init__(self, servers: dict):
        try:
            import mcp  # noqa: F401
        except ImportError as e:
            raise RuntimeError('MCP servers are configured but the `mcp` package is missing: pip install "hayula-agents[mcp]"') from e
        self.servers = servers
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True, name="hayula-mcp")
        self._thread.start()
        self._clients: dict[str, Any] = {}
        self._stops: dict[str, asyncio.Event] = {}
        self._tools: list[tuple[str, Any]] = []  # (server, mcp Tool)
        self.errors: dict[str, str] = {}
        for name, spec in servers.items():
            try:
                self._call(self._connect(name, spec), timeout=60)
            except Exception as e:
                self.errors[name] = f"{type(e).__name__}: {e}"

    def _call(self, coro, timeout: float | None = None):
        fut: Future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return fut.result(timeout)

    async def _connect(self, name: str, spec: dict):
        from mcp import Client, StdioServerParameters

        if spec.get("url"):
            target: Any = spec["url"]
        else:
            args = [os.path.expanduser(str(a)) for a in spec.get("args", [])]
            target = StdioServerParameters(
                command=spec["command"], args=args, env={**os.environ, **(spec.get("env") or {})}
            )
        ready: asyncio.Future = self._loop.create_future()
        stop = asyncio.Event()
        self._stops[name] = stop

        async def hold():
            try:
                async with Client(target) as client:
                    self._clients[name] = client
                    listed = await client.list_tools()
                    for t in _attr(listed, "tools", default=[]):
                        self._tools.append((name, t))
                    ready.set_result(True)
                    await stop.wait()
            except BaseException as e:  # noqa: BLE001 - report connection failures to the caller
                if not ready.done():
                    ready.set_exception(e)

        self._loop.create_task(hold())
        await ready

    def tools(self, approver) -> list[Tool]:
        out = []
        for server, t in self._tools:
            schema = _attr(t, "input_schema", "inputSchema", default=None) or {"type": "object", "properties": {}}
            name = _tool_name(server, t.name)

            def handler(args, _server=server, _tool=t.name):
                ok, note = approver.check(f"call MCP tool {_server}/{_tool}", json.dumps(args, ensure_ascii=False), [])
                if not ok:
                    return ToolResult(False, f"Not run. {note}")
                return self.call(_server, _tool, args)

            desc = (_attr(t, "description", default="") or "").strip()
            out.append(Tool(name, f"[MCP {server}] {desc}"[:1024], schema, handler, "mcp"))
        return out

    def call(self, server: str, tool: str, args: dict) -> ToolResult:
        client = self._clients.get(server)
        if client is None:
            return ToolResult(False, f"MCP server {server!r} is not connected")
        result = self._call(client.call_tool(tool, args), timeout=300)
        parts = []
        for c in _attr(result, "content", default=[]) or []:
            if getattr(c, "type", "") == "text":
                parts.append(c.text)
            else:
                parts.append(f"[{getattr(c, 'type', 'content')}]")
        structured = _attr(result, "structured_content", "structuredContent")
        if not parts and structured is not None:
            parts.append(json.dumps(structured, ensure_ascii=False))
        is_error = bool(_attr(result, "is_error", "isError", default=False))
        return ToolResult(not is_error, "\n".join(parts) or "(no content)")

    def close(self) -> None:
        for stop in self._stops.values():
            self._loop.call_soon_threadsafe(stop.set)
        self._loop.call_soon_threadsafe(self._loop.stop)


def open_mcp(cfg: dict) -> MCPManager | None:
    servers = (cfg.get("mcp") or {}).get("servers") or {}
    return MCPManager(servers) if servers else None
