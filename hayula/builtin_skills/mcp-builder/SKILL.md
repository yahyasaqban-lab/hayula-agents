---
name: mcp-builder
description: Design, implement, and test high-quality Model Context Protocol (MCP) servers in Python or TypeScript.
---

# MCP Server Standards

- Use `mcp` (Python) or `@modelcontextprotocol/sdk` (TypeScript) with strict schema validation (`pydantic` / `zod`).
- Name tools with clear `service_action` conventions and write concise, action-oriented docstrings explaining inputs, outputs, and failure modes.
- Keep responses compact and structured (avoid dumping megabytes of raw HTML/logs); support pagination or truncation flags.
- Return actionable error messages so the LLM can self-correct on the next turn.
- Always test with an automated eval script covering happy paths, invalid inputs, and edge cases.
