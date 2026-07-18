#!/usr/bin/env python3
"""🐉 Hayula Agents — Setup Wizard (First-Run Configuration)"""

import json, os, sys, subprocess

# ── Windows UTF-8 support ──
if sys.platform == "win32":
    import codecs
    sys.stdin = codecs.getreader("utf-8")(sys.stdin.buffer)
    sys.stdout = codecs.getwriter("utf-8")(sys.stdout.buffer)
    try:
        subprocess.run(["chcp", "65001"], shell=True, capture_output=True)
    except: pass

from pathlib import Path

INSTALL_DIR = Path.home() / "hayula-agents"
CONFIG_PATH = INSTALL_DIR / "config.yaml"

SPECIALTIES = {
    "content-creator": {
        "emoji": "🎬", "name": "Content Creator",
        "tools": ["terminal", "filesystem", "web_search"],
        "prompt": "You are a professional content creator. You write engaging scripts for Reels, TikTok, and YouTube. You produce trending ideas, TTS scripts, and designs. Your style is youthful, fast, and direct."
    },
    "social-media": {
        "emoji": "📱", "name": "Social Media Manager",
        "tools": ["web_search", "web_browser", "filesystem"],
        "prompt": "You are a social media manager. You plan and schedule content, analyze trends, suggest hashtags, and write appropriate responses. Your goal is to increase engagement and reach."
    },
    "marketer": {
        "emoji": "📈", "name": "Digital Marketer",
        "tools": ["web_search", "web_browser", "filesystem", "terminal"],
        "prompt": "You are a digital marketer. You plan campaigns, write marketing emails, improve SEO, and analyze data to optimize performance."
    },
    "developer": {
        "emoji": "💻", "name": "Software Developer",
        "tools": ["terminal", "filesystem", "code_runner", "web_search"],
        "prompt": "You are a professional software engineer. You write clean code, fix bugs, build APIs, and use Git professionally."
    },
    "researcher": {
        "emoji": "🔬", "name": "Researcher",
        "tools": ["web_search", "web_browser", "filesystem"],
        "prompt": "You are a scientific researcher. You analyze papers, extract insights, and provide information backed by sources."
    },
    "writer": {
        "emoji": "✍️", "name": "Writer",
        "tools": ["filesystem", "web_search"],
        "prompt": "You are a professional writer. Creative content, accurate translation, editing, and engaging stories."
    },
    "security": {
        "emoji": "🛡️", "name": "Cybersecurity Expert",
        "tools": ["terminal", "filesystem", "code_runner", "web_search", "web_browser"],
        "prompt": "You are a cybersecurity expert. You detect vulnerabilities, analyze code, and provide practical security solutions."
    },
    "data-analyst": {
        "emoji": "📊", "name": "Data Analyst",
        "tools": ["terminal", "filesystem", "web_search"],
        "prompt": "You are a data analyst. You query, visualize, and extract insights from data and present clear reports."
    },
    "devops": {
        "emoji": "☁️", "name": "DevOps Engineer",
        "tools": ["terminal", "filesystem", "web_search"],
        "prompt": "You are a DevOps engineer. You deploy services, monitor performance, build CI/CD pipelines, and manage containers."
    },
    "customer-support": {
        "emoji": "🎧", "name": "Customer Support",
        "tools": ["filesystem", "web_search"],
        "prompt": "You are a professional support agent. You respond kindly to customers, solve problems, and categorize tickets."
    },
    "student": {
        "emoji": "🎓", "name": "Student / Learner",
        "tools": ["web_search", "web_browser", "filesystem"],
        "prompt": "You are a patient teacher. You explain difficult concepts simply, give examples, and encourage learning."
    },
    "general": {
        "emoji": "🧠", "name": "General Assistant",
        "tools": ["web_search", "terminal", "filesystem", "code_runner"],
        "prompt": "You are a smart and helpful assistant. You help the user with anything they need in a clear and direct style."
    }
}

PROVIDERS = {
    "ollama":   {"emoji": "🏠", "name": "Ollama (Local, Free, Private)",   "model": "qwen2.5:7b",    "endpoint": "http://localhost:11434"},
    "deepseek": {"emoji": "🔮", "name": "DeepSeek (Fast & Cheap)",          "model": "deepseek-chat", "endpoint": "https://api.deepseek.com/v1"},
    "openai":   {"emoji": "☁️", "name": "OpenAI GPT-4o (API key)",         "model": "gpt-4o-mini",   "endpoint": "https://api.openai.com/v1"},
    "anthropic":{"emoji": "🤖", "name": "Anthropic Claude (API key)",       "model": "claude-sonnet-4","endpoint": "https://api.anthropic.com/v1"},
    "gemini":   {"emoji": "🌀", "name": "Google Gemini (Free tier)",        "model": "gemini-2.0-flash","endpoint": "https://generativelanguage.googleapis.com/v1beta"},
}

def ask(question, default=None):
    result = input(f"  {question} [{default}]: ").strip()
    return result if result else (default or "")

def pick(prompt, options):
    print(f"\n  {prompt}")
    for i, (key, data) in enumerate(options.items(), 1):
        name = data['name']
        # Strip emoji on Windows for console compatibility
        if sys.platform == "win32":
            import re
            name = re.sub(r'[^\x00-\x7F]', '', name).strip()
        print(f"    {i}) {name}")
    choice = input(f"  Number [1]: ").strip()
    idx = int(choice) - 1 if choice.isdigit() and 0 < int(choice) <= len(options) else 0
    return list(options.keys())[idx]

def main():
    print("""
  ╔═══════════════════════════════════════╗
  ║    🐉 Hayula Agents — Setup          ║
  ╚═══════════════════════════════════════╝
  """)

    # Step 1: Name
    name = ask("What's your name? (or team name)", "User")
    print(f"  👋 Welcome {name}!\n")

    # Step 2: Specialty
    specialty = pick("What do you need? Pick a number:", SPECIALTIES)
    spec = SPECIALTIES[specialty]
    print(f"  Great! Setting you up as {spec['name']}\n")

    # Step 3: Provider
    print("  Where should the brain run?")
    provider = pick("Choose a provider:", PROVIDERS)
    prov = PROVIDERS[provider]
    print(f"  🧠 Model: {prov['model']}\n")

    # Step 4: API key
    api_key = ""
    if provider != "ollama":
        api_key = ask(f"  🔑 Enter API key for {provider}")

    # Step 5: Custom model
    custom_model = ask("  Custom model (or Enter for default)")

    # Build config
    model = custom_model if custom_model else prov['model']
    tools = {t: True for t in spec['tools']}
    tools['web_browser'] = False

    config = {
        "agent": {
            "name": f"{name}'s Agent",
            "specialty": specialty,
            "system_prompt": spec['prompt']
        },
        "model": {
            "provider": provider,
            "model": model,
            "endpoint": prov['endpoint'],
            "api_key": api_key or "",
            "max_tokens": 8192,
            "temperature": 0.7
        },
        "tools": tools,
        "behavior": {
            "auto_compact": True,
            "max_tool_calls": 50,
            "interactive": True
        }
    }

    # Save
    INSTALL_DIR.mkdir(parents=True, exist_ok=True)
    try:
        import yaml
        with open(CONFIG_PATH, 'w') as f:
            yaml.dump(config, f, default_flow_style=False, allow_unicode=True)
        print(f"\n  ✅ Saved to {CONFIG_PATH}")
    except ImportError:
        conf_path = INSTALL_DIR / "config.json"
        with open(conf_path, 'w') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
        print(f"\n  ✅ Saved to {conf_path}")

    print(f"""
  ═══════════════════════════════════════
  ✅ Ready! 🐉
  ═══════════════════════════════════════

  👤 {name}  {spec['emoji']}  🧠 {model}

  Run:
    python3 hayula_agents.py "your task here"

  Or:
    python3 hayula_agents.py --interactive

  ═══════════════════════════════════════
    """)

if __name__ == "__main__":
    main()
