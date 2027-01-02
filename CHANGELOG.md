# Changelog

All notable changes to Hayula Agents. Dates are when the change landed on `main`.
Versions follow [Semantic Versioning](https://semver.org/) from 3.0.0 onward.

## [Unreleased]

## [3.2.0] - 2026-12-19

### Added
- **Skills**: folders with a `SKILL.md` (name, description, instructions, optional scripts and files), in the same format as Claude's skills. Only names and descriptions are in the prompt; `use_skill` loads a skill's instructions or one of its files, and `save_skill` writes a new skill to `~/hayula-agents/skills/` after asking.
- Built-in skills: `deep-research`, `diagrams`, `skill-creator`.
- `hayula skills` to list, show, create (`new`) and install skills.
- `skills` config section: `enabled`, `paths`, `disabled`. Skill folders are mounted read-only in the Docker sandbox.
- **Dashboard Files tab**: browse the workspace, download files, and upload with a button or drag and drop (200 MB per file). Uploads ask before replacing a file. The tab stays inside the workspace even when the agent may leave it.
- **Attach files** on the dashboard's Run tab: uploads to the workspace and adds the paths to the task. Taken names get a number, e.g. `data (2).csv`.
- **Dashboard Skills tab**: lists skills with their source and shows each one's instructions.
- README: browser automation with Playwright MCP.

### Fixed
- **Security:** a `tools.enabled` list is now used exactly as written. Before, `memory` and `agents` (sub-agents) were always added back, so a restricted profile (e.g. `[search, filesystem, code]`) could still save memories and start sub-agents. Settings from before 3.0 (the old wizard's `terminal: true` style, and v1 lists that include `docker`) still get both, as they did then.
- With the `memory` tools turned off, memories from earlier runs are no longer added to the prompt either (`memory.auto_recall`).

## [3.1.0] - 2026-12-19

### Added
- **Uta provider** (`--provider uta`, `localhost:8765/v1`) and Uta in the setup wizard; `uta integrate` registers Uta's tools as an MCP server.
- **One-command Windows install**: paste one line into Win+R, CMD or PowerShell. The installer installs Python with winget if needed and carries on in the same window, adds `hayula` to the user PATH, creates desktop shortcuts and starts the setup wizard.
- The installer now runs in CI on Windows (from a clone and as a single downloaded file).
- **Reading documents**: `read_file` reads PDF (with `pages`, e.g. `"2-5"`), Word, PowerPoint and Excel files as text, with headings, lists and tables kept. Excel dates are shown as dates. Older formats (.doc, .xls, .ppt) get a LibreOffice conversion hint.
- **`edit_file`**: replace an exact piece of a file instead of rewriting it. Refuses ambiguous matches, keeps Windows line endings, and parallel edits to one file can't overwrite each other.
- **`find_files`** (glob, newest first) and **`search_files`** (text or regex, `path:line:` results). Both skip `.git`, `node_modules`, virtual environments and caches, and work the same on every OS.
- `read_file` can start at a line (`offset`).
- **oMLX provider** (`--provider omlx`, `localhost:8000/v1`, key in `OMLX_API_KEY`); the setup wizard asks for the server address.
- `model.timeout`, and `base_url` / `timeout` for the fallback model.

### Changed
- README: Windows install comes first, with the one command up top; other methods are in collapsible sections. The web setup page (`setup.html`) shows the same command with a copy button.
- `install.bat` shows pip's progress instead of running silently, and installs Python from the `winget` source only.
- Local servers (Ollama, Uta, oMLX) wait up to 30 minutes for a reply instead of 5.
- `<think>…</think>` blocks from reasoning models are removed from replies.
- Re-running `hayula setup` keeps `fallback`, `max_tokens`, `timeout`, `temperature` and `effort`.
- New dependency: `pypdf`.

### Fixed
- `install.bat` is stored with CRLF line endings, so `cmd` finds its labels when it is downloaded on its own.
- The dashboard no longer says "no key" for providers that don't need one (e.g. Uta).

## [3.0.1] - 2026-12-18

### Changed
- Installers and `hayula update` download releases from GitHub by default instead of git.hayula.xyz. `HAYULA_REPO_URL` still overrides it.

## [3.0.0] - 2026-12-18

A rewrite of the agent as the `hayula` Python package.

### Added
- Native tool calling through each provider's structured API (no text parsing), with parallel tool calls.
- Approval policy for risky commands (`ask` / `always` / `never`), plus an optional Docker sandbox.
- SQLite full-text memory (Arabic included), recalled at the start of each run.
- MCP client: use tools from any MCP server over stdio or HTTP.
- JSONL run traces, browsable with `hayula runs` and in the dashboard.
- Interactive mode keeps the conversation context (`!new` resets it).
- Fallback model setting.
- Test suite (scripted fake model, no API key needed) and CI on Linux, macOS and Windows.

### Changed
- Dashboard rebuilt: listens on `127.0.0.1` only, needs a one-time token, checks the `Host` header and has no shell endpoint.
- Installers verify release archives against a SHA-256 checksum (`HAYULA_SHA256`) and install into a virtual environment.

### Fixed
- The text-based tool parser broke on any `)` in arguments; replaced by native tool calling.
- `write_file` turned line endings into CRLF on Windows; it now writes exactly what it is given.
- Installer exit status on failure.

### Security
- The old dashboard allowed remote code execution through its shell endpoint. That endpoint is gone.

## 2.x updates - 2026-07-17 to 2026-07-19

Released from `main` without version tags.

### Added
- One-command installers for Linux, macOS, WSL (`install.sh`) and Windows (`install.bat`), with desktop shortcuts on Windows.
- Interactive setup wizard (Arabic and English) with first-run detection and a `--setup` flag.
- 12 agent specialties and an HTML setup page.
- Anthropic Claude provider (native API).
- Local dashboard (`hayula dashboard`, port 5050) with config, setup, tasks and update.
- `~/.local/bin` added to PATH so `hayula` works directly.

### Fixed
- Arabic / UTF-8 output and a hang caused by emoji in the Windows console.
- `install.sh` on systems with PEP 668 (externally managed Python): installs into a venv.

## Rename - 2026-05-30 to 2026-06-13

- Dragon Agent was renamed to **Hayula Agents** and moved under HayulaLab. MIT license added.

## [2.0.0] - 2026-05-08

### Added
- Multi-agent orchestration: sub-agents, plan mode and automatic context compaction.
- Ollama support for local models.

## [1.0.3] - 2026-05-08
### Fixed
- `DONE` guard to stop loops; cleaner search result URLs.

## [1.0.2] - 2026-05-08
### Changed
- Better web search (DuckDuckGo HTML), file writes go to `~/dragon-output`.

## [1.0.1] - 2026-05-08
### Added
- Providers: Mistral, OpenAI, OpenRouter, Groq.

## [1.0.0] - 2026-05-08
- First version, as **Dragon Agent**: a general-purpose AI agent for Windows and Linux.

[Unreleased]: https://github.com/yahyasaqban-lab/hayula-agents/compare/v3.2.0...HEAD
[3.2.0]: https://github.com/yahyasaqban-lab/hayula-agents/compare/v3.1.0...v3.2.0
[3.1.0]: https://github.com/yahyasaqban-lab/hayula-agents/compare/v3.0.1...v3.1.0
[3.0.1]: https://github.com/yahyasaqban-lab/hayula-agents/releases/tag/v3.0.1
[3.0.0]: https://github.com/yahyasaqban-lab/hayula-agents/releases/tag/v3.0.0
