---
name: create-plugin
description: Scaffold a new agent plugin or extension (manifest, MCP server, tools, and tests).
---

# Plugin Scaffolding Workflow

1. **Define Interface:** Specify plugin name, commands/tools, required env vars, and permissions.
2. **Scaffold:** Create `plugin.json` (or equivalent manifest), tool handlers, and README.
3. **Test:** Add unit/integration tests covering happy paths and invalid inputs.
