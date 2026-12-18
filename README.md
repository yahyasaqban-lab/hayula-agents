[![HayulaLab](https://img.shields.io/badge/HayulaLab-Arabic_AI-orange)](https://github.com/HayulaLab)

# 🐉 Hayula Agents

**An autonomous, Arabic-first AI agent.** Give it a task in Arabic or English: it searches the web, reads pages, writes files, runs code and shell commands, splits big jobs across parallel sub-agents, and remembers what matters between runs. Part of the [HayulaLab](https://github.com/HayulaLab) ecosystem.

**وكيل ذكاء اصطناعي مستقل يدعم العربية أولاً.** أعطه مهمة بالعربي أو الإنجليزي: يبحث في الويب، يقرأ الصفحات، يكتب الملفات، يشغّل الكود والأوامر، يقسّم المهام الكبيرة على وكلاء فرعيين يعملون بالتوازي، ويتذكر المهم بين المرات.

---

## ✨ Features

| | |
|---|---|
| 🧠 **Native tool calling** | Uses each provider's structured tool-calling API (no text parsing), with parallel tool calls |
| 🔌 **Providers** | Anthropic Claude, OpenAI, DeepSeek, OpenRouter, Google Gemini, local Ollama, **[Uta](https://github.com/yahyasaqban-lab/uta)** (`:8765/v1`), or any OpenAI-compatible server; optional fallback model |
| 🛡️ **Safety** | Files stay inside a workspace folder; risky commands (`rm -rf`, `sudo`, `curl … \| sh`, …) need your approval; optional Docker sandbox |
| 🪄 **Plan mode** | Breaks a task into independent parts, runs them in parallel, then combines the results |
| 💾 **Memory** | SQLite full-text memory (Arabic included); relevant memories are recalled at the start of each run |
| 🧩 **MCP** | Use tools from any [MCP](https://modelcontextprotocol.io) server (stdio or HTTP) — including one-command integration with `uta integrate` |
| 📊 **Run history** | Every run is saved as a JSONL trace; browse it with `hayula runs` or the dashboard |
| 🖥️ **Dashboard** | Local web UI (Arabic / English): run tasks with a live log, approve commands, browse history and memory, change settings |
| 🌍 **Cross-platform** | Windows, macOS, Linux; Python 3.10+ |

---

## 🚀 Install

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

### 🪟 Windows

| الطريقة | الوصف |
|:-------|:------|
| **1 — من Git** (موصى به) | انسخ الريبو وشغّل `install.bat` |
| **2 — بدون Git** | حمّل `install.bat` وحده وشغّله |
| **3 — يدوي** | أنشئ بيئة Python بنفسك وثبّت الحزمة بـ `pip` |

#### ▶️ طريقة 1: من Git (موصى به)

```powershell
git clone https://github.com/yahyasaqban-lab/hayula-agents.git
cd hayula-agents
.\install.bat
```

أو افتح المجلد في المستكشف واضغط **نقرًا مزدوجًا** على `install.bat`.

#### ▶️ طريقة 2: بدون Git

1. افتح [صفحة الإصدارات](https://github.com/yahyasaqban-lab/hayula-agents/releases/latest) وانسخ قيمة SHA-256 الخاصة بـ Windows من ملاحظات الإصدار.
2. افتح **CMD** في أي مجلد واكتب:

```bat
curl.exe -fsSLO https://raw.githubusercontent.com/yahyasaqban-lab/hayula-agents/v3.0.1/install.bat
set HAYULA_SHA256=<checksum>
install.bat
```

يحمّل المثبّت أرشيف الإصدار من GitHub ويتحقق منه قبل التثبيت. بدون `HAYULA_SHA256` يعمل أيضًا، لكنه يطبع تحذيرًا لأن الأرشيف لم يُتحقق منه.

#### ▶️ طريقة 3: يدوي عبر PowerShell

```powershell
git clone https://github.com/yahyasaqban-lab/hayula-agents.git
cd hayula-agents
py -3 -m venv "$env:USERPROFILE\hayula-agents\venv"
& "$env:USERPROFILE\hayula-agents\venv\Scripts\python.exe" -m pip install ".[mcp,keyring]"
& "$env:USERPROFILE\hayula-agents\venv\Scripts\hayula.exe" setup
```

#### ⚙️ ماذا يفعل `install.bat`

1. يتحقق من Python 3.10+ (يثبّت Python 3.12 عبر `winget` إذا لم يجده — أغلق النافذة بعدها وشغّل المثبّت مرة أخرى).
2. يستخدم الملفات من المجلد الحالي إن كان نسخة من الريبو، وإلا يحمّل الإصدار ويتحقق منه.
3. ينشئ بيئة افتراضية في `%USERPROFILE%\hayula-agents\venv` ويثبّت الحزمة فيها.
4. ينشئ اختصارات على سطح المكتب:
   - 🐉 **Hayula Agent** — محادثة تفاعلية (`hayula --interactive`)
   - 📊 **Hayula Dashboard** — لوحة التحكم (`hayula dashboard`)
   - 🎯 **Hayula Setup** — الإعداد واختيار المزوّد ومفتاح API (`hayula setup`)

#### 📍 مواقع الملفات بعد التثبيت

```
%USERPROFILE%\hayula-agents\
├── venv\Scripts\hayula.exe   ← الأمر نفسه
├── config.yaml                ← الإعدادات
├── secrets.env                ← مفاتيح API (إن لم يُستخدم keyring)
├── memory.db                  ← الذاكرة
└── runs\                      ← سجل التشغيلات
%USERPROFILE%\hayula-output\  ← مجلد العمل الافتراضي للملفات التي ينشئها الوكيل
```

#### 💡 تشغيل `hayula` من أي نافذة

المثبّت لا يضيف `hayula` إلى PATH. استخدم الاختصارات، أو المسار الكامل:

```bat
"%USERPROFILE%\hayula-agents\venv\Scripts\hayula.exe" "مهمتك هنا"
```

أو أضف المجلد إلى PATH مرة واحدة (ثم افتح نافذة جديدة):

```powershell
[Environment]::SetEnvironmentVariable("Path", [Environment]::GetEnvironmentVariable("Path", "User") + ";$env:USERPROFILE\hayula-agents\venv\Scripts", "User")
```

Installer options (environment variables): `HAYULA_REF` (release tag), `HAYULA_SHA256`, `HAYULA_EXTRAS` (e.g. `mcp,browser,keyring`), `HAYULA_HOME`.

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

hayula dashboard          # web UI at http://127.0.0.1:5050 (opens with a one-time token)
hayula runs               # past runs;   hayula runs <id>   to replay one
hayula memory search btc  # memory:      list | search | add | forget
hayula update --ref v3.0.1 --sha256 <checksum>
```

`python hayula_agents.py "task"` still works from a clone.

> **Using with [Uta](https://github.com/yahyasaqban-lab/uta):** Run `uta integrate` once to register Uta's 22 coding tools (file edits, git, LSP diagnostics, diffs) as an MCP server in `~/hayula-agents/config.yaml`, or start `uta api` and use `--provider uta`. Both tools also share `~/hayula-agents/secrets.env` automatically.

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
  provider: anthropic       # anthropic | openai | deepseek | openrouter | gemini | ollama | uta
  model: claude-opus-5-5
  fallback: {provider: openrouter, model: openrouter/auto}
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

## 📜 License

MIT © Yahya Saqban
