# Verified facts

Drafted from the founder's own earlier notes, which may be out of date. **Every row is UNVERIFIED until you check it.** Add the source and date, then change the status to `verified`.

| Product | Fact | Source | Checked | Status |
|---|---|---|---|---|
| Uta | Open-source local-first AI coding agent platform by HayulaLab | `README.md`, `pyproject.toml` | 2026-12-23 | verified |
| Uta (version) | Version `7.2.2`, requires Python `>=3.9` | `pyproject.toml`, `src-tauri/tauri.conf.json`, `vscode-extension/package.json` | 2026-12-23 | verified |
| Uta (license & pricing) | MIT License; free, zero subscription, no vendor lock-in (runs free local models or user-provided API keys) | `LICENSE`, `pyproject.toml`, `README.md` | 2026-12-23 | verified |
| Uta (surfaces & platforms) | 6 core surfaces (Terminal, Chat, Textual TUI, Web GUI/API, CLI, Daemon with Telegram & Discord gateways), plus Tauri v2 Desktop app (macOS, Windows, Linux), VS Code extension (`.vsix`), and Chrome side-panel extension | `README.md`, `src-tauri/tauri.conf.json`, `config.py` | 2026-12-23 | verified |
| Uta (models & offline mode) | Model-agnostic across local providers (Ollama, Hayula/SAIF, llama.cpp, MLX/oMLX, vLLM, LM Studio, Jan, KoboldCpp, LocalAI) and cloud APIs (Anthropic Claude, OpenAI, Google Gemini, DeepSeek, Mistral, Groq, OpenRouter, xAI, Together, Fireworks, DashScope); offline only when configured with a local provider | `config.py`, `core.py` | 2026-12-23 | verified |
| Uta (agent capabilities) | Workspace file/edit/search/shell/git tools, Playwright browser runtime (`browser_action`, `browser_screenshot`), native `deep_research`, `hayula-siyaq` token compression, LSP diagnostics, MCP client & `uta-mcp` server (27 stdio tools), lifecycle hooks (`hooks.json`), commands-as-markdown (`~/.uta/commands/`), persistent local memory (`~/.uta/memory/`), scheduler, and 121 bundled on-demand `SKILL.md` skills | `core.py`, `tools/`, `siyaq_bridge.py`, `deep_research.py`, `skills/` | 2026-12-27 | verified |
| Hayula Agents | Version `3.2.0`, MIT License; autonomous, Arabic-first AI agent framework for Windows, macOS, Linux, and Android/Termux with tools, Playwright browser runtime (`browser_action`), parallel sub-agents, SQLite memory, Docker sandbox, MCP client, 121 bundled on-demand `SKILL.md` skills, and a local web dashboard | `yahyasaqban-lab/hayula-agents` (`hayula/__init__.py`, `hayula/browser.py`, `pyproject.toml`, `README.md`) | 2026-12-27 | verified |
| Hayula IDE | Version `2.1.0`, MIT License; VSCodium-based local-first AI IDE for macOS, Linux, and Windows preconfigured with Uta Agent (`:8765/v1`), Local AI Studio (`:8080/v1`), Ollama, and `hayula-skills.vsix` | `yahyasaqban-lab/hayula-ide` (`config.yaml`, `LICENSE`, `README.md`) | 2026-12-23 | verified |
| Local AI Studio | Multi-platform offline GGUF workbench powered by `llama.cpp` for Android, iPhone, iPad, macOS, and Windows with `UtaA2aClient` (`:8650`) and `HayulaBridge` | `yahyasaqban-lab/local-ai-studio` (`README.md`, `shared/agents/`) | 2026-12-23 | verified |
| Hayula Stack | Unified one-command installer, hardware model recommender, and launcher for Uta, Hayula Agents, and Local AI Studio | `yahyasaqban-lab/hayula-stack` (`README.md`) | 2026-12-23 | verified |
| Hayula Labs | Local-first AI infrastructure for the MENA region | | | UNVERIFIED |
| Hayula Skills | Version 1.0.0 published | | | UNVERIFIED |
| Rushd | Decision-support platform at rushd.hayula.xyz | | | UNVERIFIED |
| Averroes-7B-v2 | LoRA fine-tune, rank 64. Base model: FILL IN | | | UNVERIFIED |

## To fill in

Supported platforms and minimum hardware, license for each product, pricing, support contact, which components can call a cloud provider, data stored and where, known limitations.
