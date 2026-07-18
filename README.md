[![HayulaLab](https://img.shields.io/badge/HayulaLab-Arabic_AI-orange)](https://github.com/HayulaLab)

# 🐉 Hayula Agents

**Autonomous AI Agent Framework** — Build, deploy, and orchestrate AI agents. Part of the [HayulaLab](https://github.com/HayulaLab) ecosystem.

## 📁 Repository Structure

```
hayula-agents/
├── hayula_agents.py              ← Agent engine (cross-platform)
├── hayula_agents_singlefile.py   ← Single-file version
├── setup_wizard.py               ← Setup wizard (macOS / Linux)
├── setup.html                    ← Web setup UI (any platform)
├── install.bat                   ← 🪟 Windows one-click installer
├── install.sh                    ← 🍎🐧 macOS / Linux installer
├── config/
│   ├── default.yaml              ← Default configuration
│   └── agent_config.yaml         ← Custom agent config
├── examples/
│   ├── code-gen.sh               ← Code generation example
│   ├── research.sh               ← Research agent example
│   └── trading.sh                ← Trading agent example
├── README.md
└── LICENSE
```

## ✨ Features

- 🧠 **Autonomous execution** — agents that plan and act independently
- 🔧 **Tool integration** — connect to APIs, databases, services
- 💾 **Persistent memory** — remember across sessions
- 🔄 **Multi-step workflows** — break complex tasks into sub-tasks
- 📊 **Observability** — trace and debug agent decisions
- 🌍 **Cross-platform** — Windows, macOS, Linux

---

## 🚀 Installation

### 🪟 Windows

| الطريقة | الوصف |
|:-------|:------|
| **طريقة 1 — تلقائي** (موصى به) | اضغط نقرًا مزدوجًا على `install.bat` |
| **طريقة 2 — يدوي** | شغل PowerShell أو CMD كمسؤول واكتب الأوامر |

#### ▶️ طريقة 1: التثبيت بنقرة واحدة (install.bat)
1. افتح الرابط: [`install.bat`](https://git.hayula.xyz/y7/hayula-agents/raw/branch/main/install.bat)
2. احفظ الملف على سطح المكتب
3. اضغط **نقرًا مزدوجًا** — كل شيء يتثبت تلقائيًا ✅

> الملف يعمل تلقائيًا على:
> - التحقق من وجود Python (يتحمله إن لم يكن)
> - تحميل ملفات الـ agent
> - تثبيت الحزم المطلوبة
> - إنشاء اختصارات على سطح المكتب

#### ▶️ طريقة 2: يدوي عبر PowerShell
```powershell
# 1. تحميل الريبو
git clone https://git.hayula.xyz/y7/hayula-agents.git
cd hayula-agents

# 2. تشغيل التثبيت
.\install.bat

# أو يدوي:
pip install openai pyyaml requests httpx
python setup_wizard.py
```

#### ▶️ طريقة 3: (بدون Git)
```powershell
# PowerShell (كمسؤول)
mkdir "$env:USERPROFILE\hayula-agents"
cd "$env:USERPROFILE\hayula-agents"

# تحميل الملفات
Invoke-WebRequest -Uri "https://git.hayula.xyz/y7/hayula-agents/raw/branch/main/hayula_agents.py" -OutFile "hayula_agents.py"
Invoke-WebRequest -Uri "https://git.hayula.xyz/y7/hayula-agents/raw/branch/main/setup_wizard.py" -OutFile "setup_wizard.py"
Invoke-WebRequest -Uri "https://git.hayula.xyz/y7/hayula-agents/raw/branch/main/setup.html" -OutFile "setup.html"

# تثبيت الحزم
pip install openai pyyaml requests httpx

# شغل
python hayula_agents.py "مهمتك هنا"
```

#### 📍 مواقع الملفات بعد التثبيت (Windows)
```
%USERPROFILE%\hayula-agents\
├── hayula_agents.py
├── setup_wizard.py
├── setup.html
├── config\default.yaml
└── ...
```

#### 🖥️ اختصارات سطح المكتب (ينشئها install.bat)
- 🐉 **Hayula Agent** — تشغيل مباشر (CMD → agent)
- 🎯 **Hayula Setup** — فتح واجهة الإعداد (setup.html)

---

### 🍎 macOS

| Method | Command |
|:-------|:--------|
| **Recommended** | `bash install.sh` |
| **Manual** | `python3 hayula_agents.py "task"` |

```bash
# 1. Clone the repo
git clone https://git.hayula.xyz/y7/hayula-agents.git
cd hayula-agents

# 2. One-click install
bash install.sh

# Or manual:
pip3 install openai pyyaml requests httpx
python3 setup_wizard.py
python3 hayula_agents.py "Research Bitcoin price and create a report"
```

#### 📍 File locations (macOS)
```
~/hayula-agents/
├── hayula_agents.py
├── setup_wizard.py
├── setup.html
├── config/
└── examples/
```

---

### 🐧 Linux

```bash
# 1. Clone
git clone https://git.hayula.xyz/y7/hayula-agents.git
cd hayula-agents

# 2. Install
bash install.sh

# Or manual:
pip3 install openai pyyaml requests httpx
python3 setup_wizard.py
python3 hayula_agents.py "Your task here"
```

---

## 🎯 Quick Start

```bash
# Run with a task
python hayula_agents.py "Research Bitcoin price and create a report"

# Run with config
python hayula_agents.py --config config/agent_config.yaml "Build a trading dashboard"

# Plan mode
python hayula_agents.py --plan "Create a weather app"

# Interactive mode
python hayula_agents.py --interactive
```

## 🖥️ Web Setup UI

Open `setup.html` in any browser for a visual setup wizard:

```
# From terminal:
open setup.html        # macOS
start setup.html       # Windows
xdg-open setup.html    # Linux
```

## ⚙️ Configuration

Edit `config/default.yaml` to customize:

```yaml
agent:
  name: "Hayula Agents"
  version: "2.0.0"

model:
  provider: "deepseek"     # or: openai, anthropic, google
  model: "deepseek-chat"
  temperature: 0.7
  max_tokens: 4096

tools:
  enabled: ["terminal", "filesystem", "search", "code"]

execution:
  max_iterations: 100
  timeout_minutes: 30
```

## 📦 Requirements

- Python 3.10+
- pip (Python package manager)
- Internet connection (for API calls)

Platform-specific:
| Platform | Additional |
|:---------|:-----------|
| Windows  | — |
| macOS    | Xcode CLI tools (`xcode-select --install`) |
| Linux    | build-essential (`apt install build-essential`) |

## 📜 License

MIT © Yahya Saqban
