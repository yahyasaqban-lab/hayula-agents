<p align="center">
  <img src="docs/brand/x-header.png" alt="Hayula AI Lab — Matter takes form." width="100%">
</p>

[![CI](https://github.com/yahyasaqban-lab/hayula-agents/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/yahyasaqban-lab/hayula-agents/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/yahyasaqban-lab/hayula-agents?color=F97316)](https://github.com/yahyasaqban-lab/hayula-agents/releases/latest)
![Python](https://img.shields.io/badge/python-3.10%2B-111827)
![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-111827)
[![License: MIT](https://img.shields.io/badge/license-MIT-FACC15)](LICENSE)
[![Hayula AI Lab](https://img.shields.io/badge/Hayula_AI_Lab-Arabic_First-F97316)](https://github.com/yahyasaqban-lab/hayula-stack)

# Hayula Agents

**Matter takes form.** · **المادة تأخذ شكلها** — *Sovereign, local-first AI*

**An autonomous, Arabic-first AI agent by Hayula AI Lab.** Give Hayula a task in Arabic or English: it searches the web, reads pages, writes files, runs code and shell commands, splits big jobs across parallel sub-agents, and remembers what matters between runs.

**وكيل ذكاء اصطناعي محلي وسيادي يدعم العربية أولاً من مختبر هيولى للذكاء الاصطناعي.** أعطه مهمة بالعربي أو الإنجليزي: يبحث في الويب، يقرأ الصفحات، يكتب الملفات، يشغّل الكود والأوامر، يقسّم المهام الكبيرة على وكلاء فرعيين يعملون بالتوازي، ويتذكر المهم بين المرات.

<p align="center">
  <img src="docs/brand/four-part-bar.svg" alt="" width="100%" height="6">
</p>

<p align="center"><img src="docs/dashboard.png" alt="Hayula Agents dashboard (Arabic)" width="800"></p>

## ⚡ One-Command Install

**Requirements:** Python 3.10+ only. **Git is NOT required** on Windows.

```bash
# macOS / Linux
curl -fsSL https://raw.githubusercontent.com/yahyasaqban-lab/hayula-agents/main/install.sh | bash
```

```powershell
# Windows (PowerShell)
irm https://raw.githubusercontent.com/yahyasaqban-lab/hayula-agents/main/install.ps1 | iex
```

Then run `hayula setup`.

---

## 📸 Screenshots

| Mobile Dashboard (Arabic RTL) | Desktop Settings (`ollama/qwen2.5:7b`) |
| :---: | :---: |
| ![Hayula Mobile Dashboard](screenshots/dashboard-mobile-ar.jpg) | ![Hayula Desktop Settings](screenshots/dashboard-settings.jpg) |

---

## ✨ Features

| | |
|---|---|
| 🧠 **Native tool calling** | Uses each provider's structured tool-calling API (no text parsing), with parallel tool calls |
| 🔌 **Providers** | Anthropic Claude, OpenAI, DeepSeek, OpenRouter, Google Gemini, local Ollama, oMLX (Apple Silicon), **[Uta](https://github.com/yahyasaqban-lab/uta)** (`:8765/v1`), or any OpenAI-compatible server; optional fallback model |
| 📄 **Files & documents** | Reads PDF, Word, PowerPoint and Excel files as text and creates new ones (Arabic laid out right-to-left); edits part of a file instead of rewriting it; finds files by name and searches inside them (Arabic included) |
| 🧰 **Skills** | Folders of instructions the agent loads when a task needs them, in the same format as Claude's skills. Built in: deep research, diagrams, and a skill for writing new skills; add your own or install existing ones |
| 🛡️ **Safety** | Files stay inside a workspace folder; risky commands (`rm -rf`, `sudo`, `curl … \| sh`, …) need your approval; optional Docker sandbox |
| 🪄 **Plan mode** | Breaks a task into independent parts, runs them in parallel, then combines the results |
| 💾 **Memory** | SQLite full-text memory (Arabic included); relevant memories are recalled at the start of each run |
| 🧩 **MCP** | Use tools from any [MCP](https://modelcontextprotocol.io) server (stdio or HTTP) — including one-command integration with `uta integrate` |
| 📊 **Run history** | Every run is saved as a JSONL trace; browse it with `hayula runs` or the dashboard |
| 🖥️ **Dashboard** | Local web UI (Arabic / English): run tasks with a live log, approve commands, upload and download workspace files, browse history, memory and skills, change settings |
| 🌍 **Cross-platform** | Windows, macOS, Linux; Python 3.10+ |

---

## 🚀 Install

### 🪟 Windows — أمر واحد فقط

**1.** اضغط <kbd>Win</kbd> + <kbd>R</kbd>

**2.** الصق هذا السطر واضغط <kbd>Enter</kbd>:

```bat
cmd /c "curl.exe -fsSLo %PUBLIC%\hayula-install.bat https://raw.githubusercontent.com/yahyasaqban-lab/hayula-agents/main/install.bat && %PUBLIC%\hayula-install.bat"
```

**3.** انتظر حتى ينتهي، ثم اختر المزوّد والصق مفتاح API عندما يُطلب منك. هذا كل شيء ✅

بعدها اضغط نقرًا مزدوجًا على **🐉 Hayula Agent** في سطح المكتب لتبدأ.

> يعمل السطر نفسه أيضًا إذا لصقته في CMD أو PowerShell. لا تحتاج Git ولا صلاحيات مسؤول، وإذا لم يكن Python مثبتًا فسيثبّته المثبّت تلقائيًا.

<details>
<summary><b>ماذا يحدث أثناء التثبيت؟</b></summary>

1. يتحقق من Python 3.10+ ويثبّت Python 3.12 عبر `winget` إذا لم يجده.
2. يحمّل الإصدار من GitHub.
3. ينشئ بيئة افتراضية في `%USERPROFILE%\hayula-agents\venv` ويثبّت الحزمة فيها.
4. يضيف الأمر `hayula` إلى PATH (افتح نافذة جديدة لاستخدامه).
5. ينشئ اختصارات على سطح المكتب:
   - 🐉 **Hayula Agent** — محادثة تفاعلية
   - 📊 **Hayula Dashboard** — لوحة التحكم
   - 🎯 **Hayula Setup** — تغيير المزوّد أو مفتاح API
6. يفتح الإعداد لتختار المزوّد وتدخل مفتاح API.

الملفات بعد التثبيت:

```
%USERPROFILE%\hayula-agents\
├── venv\Scripts\hayula.exe   ← الأمر نفسه
├── config.yaml                ← الإعدادات
├── secrets.env                ← مفاتيح API (إن لم يُستخدم keyring)
├── memory.db                  ← الذاكرة
└── runs\                      ← سجل التشغيلات
%USERPROFILE%\hayula-output\  ← مجلد العمل للملفات التي ينشئها الوكيل
```

</details>

<details>
<summary><b>للمتقدمين: من Git، أو مع التحقق من checksum، أو يدوي</b></summary>

**من Git:**

```powershell
git clone https://github.com/yahyasaqban-lab/hayula-agents.git
cd hayula-agents
.\install.bat
```

**مع التحقق من checksum:** خذ قيمة SHA-256 الخاصة بـ Windows من [ملاحظات الإصدار](https://github.com/yahyasaqban-lab/hayula-agents/releases/latest)، ثم في CMD:

```bat
curl.exe -fsSLO https://raw.githubusercontent.com/yahyasaqban-lab/hayula-agents/v3.2.0/install.bat
set HAYULA_SHA256=<checksum>
install.bat
```

**يدوي:**

```powershell
git clone https://github.com/yahyasaqban-lab/hayula-agents.git
cd hayula-agents
py -3 -m venv "$env:USERPROFILE\hayula-agents\venv"
& "$env:USERPROFILE\hayula-agents\venv\Scripts\python.exe" -m pip install ".[mcp,keyring]"
& "$env:USERPROFILE\hayula-agents\venv\Scripts\hayula.exe" setup
```

</details>

### 🍎 macOS / 🐧 Linux

```bash
git clone https://github.com/yahyasaqban-lab/hayula-agents.git
cd hayula-agents
bash install.sh          # installs into ~/hayula-agents/venv and adds the `hayula` command
hayula setup             # choose a provider and store your API key securely
```

Or with [uv](https://docs.astral.sh/uv/) / pipx: `uv tool install .` (add extras with `uv tool install ".[mcp,browser]"`).

Without a clone, download `install.sh` from the release page and pass the checksum published there:

```bash
HAYULA_SHA256=<checksum> bash install.sh
```

Installer options (environment variables): `HAYULA_REF` (release tag), `HAYULA_SHA256`, `HAYULA_EXTRAS` (e.g. `mcp,browser,keyring`), `HAYULA_HOME`, and on Windows `HAYULA_NO_SETUP=1` to skip the setup wizard at the end.

---

## 🎯 Usage

```bash
hayula "Research the Bitcoin price this week and write a report to btc.md"
hayula "ابحث عن أفضل مكتبات بايثون لتحليل البيانات واكتب مقارنة"
hayula --plan "Build a small weather web app with a README"    # parallel sub-agents
hayula -i                                                     # interactive chat (keeps context; !new resets)
hayula --sandbox "Install pandas and analyse data.csv"         # commands run in Docker
hayula --provider ollama --model qwen2.5:7b "…"               # one-off provider/model
hayula --provider uta "Refactor project and run tests"         # route via local Uta agent (:8765/v1)
hayula --provider omlx "Summarise report.pdf"                 # local oMLX server (:8000/v1)

hayula dashboard          # web UI at http://127.0.0.1:5050 (opens with a one-time token)
hayula runs               # past runs;   hayula runs <id>   to replay one
hayula memory search btc  # memory:      list | search | add | forget
hayula update --ref v3.2.0 --sha256 <checksum>
```

`python hayula_agents.py "task"` still works from a clone.

> **Using a local oMLX server (Apple Silicon):** run `hayula setup`, choose **oMLX**, paste the server's API key, and give the server address: `http://localhost:8000/v1` on the Mac itself, or e.g. `http://127.0.0.1:18000/v1` through an SSH tunnel from another machine. Local servers get a 30-minute reply timeout, because big models may load on demand and write slowly; change it with `model.timeout`. `<think>` blocks from reasoning models are removed from replies.

> **Using with [Uta](https://github.com/yahyasaqban-lab/uta):** Run `uta integrate` once to register Uta's 22 coding tools (file edits, git, LSP diagnostics, diffs) as an MCP server in `~/hayula-agents/config.yaml`, or start `uta api` and use `--provider uta`. Both tools also share `~/hayula-agents/secrets.env` automatically.

### Skills

A skill is a folder with a `SKILL.md` file: a short `name` and `description` at the top, then instructions, plus any scripts or reference files it needs. Only names and descriptions go into the agent's prompt; it loads a skill's instructions when a task matches, so adding skills costs little.

```bash
hayula skills                         # list skills (built-in, yours, and any extra folders)
hayula skills show deep-research      # read one
hayula skills new weekly-report       # start your own in ~/hayula-agents/skills/weekly-report/
hayula skills install ./some-skill    # copy a skill folder in, e.g. one written for Claude
hayula "Make a skill for how we write release notes"   # the agent writes it (and asks you first)
```

Built in: **deep-research** (multi-source report with citations), **diagrams** (Mermaid diagrams and charts, including Arabic labels), and **skill-creator** (how to write a good skill). A skill in `~/hayula-agents/skills/` with the same name replaces a built-in one.

Skills written for Claude, such as those in [anthropics/skills](https://github.com/anthropics/skills), use the same format and can be installed as they are; check each one's license. Some refer to Claude's own tools (such as `Bash` or `Read`) or to software Claude's sandbox has installed; the model can usually use Hayula's equivalents, but try a skill once before relying on it.

> Only install skills you trust: their instructions steer the agent, and their scripts run with your approval settings.

Config: `skills.enabled` (default `true`), `skills.paths` (extra folders, e.g. a shared team folder), `skills.disabled` (names to hide). In the Docker sandbox, skill folders are mounted read-only at `/skills/`.

### Dashboard

`hayula dashboard` opens a local web page (Arabic or English) with these tabs:

- **Run**: type a task and watch the live log; approval requests appear as buttons. **📎 Attach files** uploads files to the workspace and tells the agent where they are. A name that is already taken gets a number, e.g. `data (2).csv`.
- **History**: past runs.
- **Files**: browse the workspace (`~/hayula-output/`), download what the agent made, and upload files with the button or by dragging them onto the page. Uploads never replace a file without asking. The limit is 200 MB per file.
- **Memory**: list and search memories.
- **Skills**: every skill, where it comes from, and its instructions. Read-only; add skills with `hayula skills` or by asking the agent.
- **Settings**: provider, model, API key, reply language and approval policy.

The Files tab only sees the workspace, even when `safety.allow_outside_workspace` lets the agent go further. Uploaded names are cleaned (folders and characters Windows doesn't allow are removed) and Arabic names are kept.

### Creating documents

Ask for a report, a spreadsheet or a slide deck and the agent writes it with `create_document`. The file type comes from the name: `.docx`, `.xlsx`, `.pptx` or `.pdf`.

```bash
hayula "Summarise sales.csv into report.docx with a table per region"
hayula "Make a 5-slide deck, plan.pptx, about our Q1 roadmap"
hayula "اكتب تقريراً عن نتائج الربع في report.pdf"
```

- **Word, PowerPoint:** headings, paragraphs, bold and italic, links, bullet and numbered lists, tables, quotes, code and page breaks. In a deck each top-level heading starts a slide; the first slide becomes a title slide.
- **Excel:** one or more sheets. Numbers stay numbers, ISO dates (`2026-01-31`) become dates, and formulas such as `=SUM(B2:B9)` are calculated when the file is opened. The header row is bold and stays in view while scrolling.
- **Arabic:** paragraphs, tables, slides and sheets whose text starts in Arabic are laid out right-to-left.
- **PDF** is rendered with Chromium from the `browser` extra (`pip install "hayula-agents[browser]"`, then `playwright install chromium` once). If that isn't installed but LibreOffice is, Hayula converts through LibreOffice. Word, Excel and PowerPoint files need nothing extra.

For a fixed company look (letterhead, a slide template), keep a styled example in the workspace and ask the agent to follow it, or add a skill for it.

### Browser automation

To let the agent use a real browser (open pages, click, fill in forms, take screenshots), add Microsoft's [Playwright MCP](https://github.com/microsoft/playwright-mcp) server. It needs [Node.js](https://nodejs.org) and the `mcp` extra (`pip install "hayula-agents[mcp]"`, or `HAYULA_EXTRAS=mcp` when installing):

```yaml
mcp:
  servers:
    browser:
      command: npx
      args: ["-y", "@playwright/mcp@latest", "--headless", "--isolated"]
```

`--isolated` starts each session with an empty browser profile, so the agent isn't signed in to your accounts; `--headless` hides the window (leave it out to watch). To keep the browser on certain sites, add `"--allowed-origins", "https://example.com;https://docs.example.com"`. The first run downloads the server; if it says a browser is missing, run `npx playwright install chromium` once.

> MCP tools don't go through the command checks under `safety.approval: ask`. If the agent should ask before each browser action (clicks, form submissions), use `safety.approval: always`. Web pages can contain text written to steer the agent, so don't give it a browser that is signed in to accounts you care about.

For reading pages, the built-in `browse` tool is enough; with the `browser` extra it renders JavaScript-heavy pages first.

### Approvals

By default (`safety.approval: ask`) the agent asks before commands that delete recursively, use `sudo`, pipe downloads into a shell, touch credentials, install software, and similar. `always` asks before every command; `never` (or `--yes`) never asks. With no terminal to ask (cron, CI), such commands are refused. In the dashboard, approvals appear as buttons in the live log. When the Docker sandbox is on, `ask` doesn't prompt, because commands can only reach the workspace.

---

## ⚙️ Configuration

`hayula setup` writes `~/hayula-agents/config.yaml`. Every key is optional; see [`config/example.yaml`](config/example.yaml) for all of them. The most useful:

```yaml
agent:
  language: auto            # reply language: auto | ar | en
  system_prompt: ""         # role / persona
model:
  provider: anthropic       # anthropic | openai | deepseek | openrouter | gemini | ollama | uta | omlx
  model: claude-opus-5-5
  # base_url: http://127.0.0.1:18000/v1   # a different server address (OpenAI-compatible)
  # timeout: 600            # seconds per reply; default 300, or 1800 for local servers
  fallback: {provider: openrouter, model: openrouter/auto}   # may also set base_url and timeout
safety:
  approval: ask             # ask | always | never
sandbox:
  enabled: false            # run commands and Python in Docker
mcp:
  servers:
    files:
      command: npx
      args: ["-y", "@modelcontextprotocol/server-filesystem", "~/hayula-output"]
```

Config is looked up in this order: `--config`, `$HAYULA_CONFIG`, `./config.yaml`, `~/hayula-agents/config.yaml`. Configs written by older versions are still read.

### API keys

API keys are **never** stored in the config file. Lookup order:

1. Environment variable: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, `OPENROUTER_API_KEY`, `GEMINI_API_KEY`
2. OS keychain, when the `keyring` extra is installed (`pip install "hayula-agents[keyring]"`)
3. `~/hayula-agents/secrets.env`, readable only by you (mode 600)

For Anthropic you can also sign in with `ant auth login` instead of using a key. Old configs with `api_key:` still work and show a warning; `hayula setup` moves the key to secure storage.

### Files

| Path | What |
|---|---|
| `~/hayula-output/` | the agent's workspace: everything it creates (`execution.workspace`, `$HAYULA_OUTPUT`) |
| `~/hayula-agents/config.yaml` | configuration |
| `~/hayula-agents/runs/*.jsonl` | run traces |
| `~/hayula-agents/memory.db` | memory |

---

## 🧪 Development

```bash
uv venv && uv pip install -e ".[dev,mcp]"
.venv/bin/pytest -q
.venv/bin/ruff check .
```

The tests use a scripted fake model, so they need no API key. CI runs them on Linux, macOS and Windows.

### Project layout

```
hayula/
├── agent.py          agent loop, compaction, plan mode
├── providers.py      Anthropic + OpenAI-compatible clients, native tool calling, fallback
├── tools.py          web, files, shell, Python, sub-agents, memory tools
├── documents.py      PDF, Word, PowerPoint and Excel text extraction
├── document_writer.py  creating Word, Excel, PowerPoint and PDF files from Markdown
├── skills.py         skill loading (SKILL.md), use_skill / save_skill
├── builtin_skills/   skills that ship with Hayula
├── safety.py         approval policy and risky-command detection
├── memory.py         SQLite + FTS5 memory
├── mcp_client.py     MCP server tools
├── trace.py          JSONL run traces
├── config.py         config loading and legacy-format migration
├── keystore.py       API key storage
├── i18n.py           Arabic / English strings and prompts
├── cli.py            `hayula` command
├── setup_wizard.py   `hayula setup`
└── dashboard/        local web UI (server.py + static/)
```

---

## 🔐 Security notes

- The dashboard listens on `127.0.0.1` only and needs the token printed when it starts. It checks the `Host` header (DNS-rebinding protection), sends no CORS headers, and has no endpoint for arbitrary shell commands.
- The agent can run commands on your machine. Keep `safety.approval: ask` (the default), or use `sandbox.enabled: true` for untrusted tasks.
- Content the agent reads from the web can try to steer it (prompt injection). Approvals and the sandbox are your safety net; review what it asks to run.

## 🤝 Contributing

Issues and pull requests are welcome, in Arabic or English. See [CONTRIBUTING.md](CONTRIBUTING.md), and report security issues privately as described in [SECURITY.md](SECURITY.md). Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## 📜 License

MIT © Yahya Saqban
