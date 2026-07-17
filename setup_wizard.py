#!/usr/bin/env python3
"""🐉 Hayula Agents — Setup Wizard (First-Run Configuration)"""

import json, os, sys, subprocess
from pathlib import Path

INSTALL_DIR = Path.home() / "hayula-agents"
CONFIG_PATH = INSTALL_DIR / "config.yaml"

SPECIALTIES = {
    "developer": {
        "emoji": "💻", "name": "Developer",
        "desc": "Code, debug, build projects, review PRs",
        "tools": ["terminal", "filesystem", "code_runner", "web_search"],
        "system_prompt": "You are a senior software engineer. Write clean, production-ready code. Always explain your reasoning."
    },
    "researcher": {
        "emoji": "🔬", "name": "Researcher",
        "desc": "Analyze papers, search, summarize, extract insights",
        "tools": ["web_search", "web_browser", "filesystem"],
        "system_prompt": "You are a research scientist. Analyze deeply, cite sources, and provide evidence-based conclusions."
    },
    "writer": {
        "emoji": "✍️", "name": "Writer",
        "desc": "Content creation, editing, translation, storytelling",
        "tools": ["filesystem", "web_search"],
        "system_prompt": "You are a professional writer. Create engaging, well-structured content with perfect grammar and style."
    },
    "security": {
        "emoji": "🛡️", "name": "Security Researcher",
        "desc": "Audit code, pentest, analyze threats, reverse engineer",
        "tools": ["terminal", "filesystem", "code_runner", "web_search", "web_browser"],
        "system_prompt": "You are an expert security researcher. Analyze vulnerabilities thoroughly, suggest mitigations, and follow ethical guidelines."
    },
    "student": {
        "emoji": "🎓", "name": "Student",
        "desc": "Learn topics, get explanations, homework help",
        "tools": ["web_search", "web_browser", "filesystem"],
        "system_prompt": "You are a patient tutor. Explain complex topics simply, provide examples, and encourage learning."
    },
    "general": {
        "emoji": "🧠", "name": "General Assistant",
        "desc": "Help with anything — questions, tasks, research",
        "tools": ["web_search", "terminal", "filesystem", "code_runner"],
        "system_prompt": "You are a capable AI assistant. Help the user with whatever they need, being thorough and clear."
    }
}

def ask(question, default=None):
    """Ask user with optional default."""
    if default:
        result = input(f"  {question} [{default}]: ").strip()
        return result if result else default
    return input(f"  {question}: ").strip()

def choose(question, options, default=1):
    """Menu selection."""
    print(f"\n  {question}")
    for i, (key, data) in enumerate(options.items(), 1):
        print(f"    {i}) {data['emoji']} {data['name']} — {data['desc']}")
    choice = input(f"  Choice [{default}]: ").strip()
    idx = int(choice) - 1 if choice.isdigit() and 0 < int(choice) <= len(options) else default - 1
    return list(options.keys())[idx]

def main():
    print("""
  ╔═══════════════════════════════════════╗
  ║    🐉 Hayula Agents — Setup Wizard    ║
  ╚═══════════════════════════════════════╝
    """)

    # Step 1: Identity
    name = ask("What should I call you?", "User")
    print(f"  👋 Welcome, {name}!\n")

    # Step 2: Specialty
    specialty = choose("Select your focus:", SPECIALTIES)
    spec = SPECIALTIES[specialty]
    print(f"  {spec['emoji']} Great choice! I'll configure as a {spec['name']}.\n")

    # Step 3: Provider
    print("  AI Provider (where my brain runs):")
    providers = {
        "ollama":   {"name": "Ollama (local, free, private)", "model": "qwen2.5:7b",   "endpoint": "http://localhost:11434"},
        "openai":   {"name": "OpenAI (GPT-4o, needs API key)", "model": "gpt-4o-mini",  "endpoint": "https://api.openai.com/v1"},
        "anthropic":{"name": "Anthropic (Claude, needs API key)","model": "claude-sonnet-4","endpoint": "https://api.anthropic.com/v1"},
        "deepseek": {"name": "DeepSeek (fast & cheap)",        "model": "deepseek-chat","endpoint": "https://api.deepseek.com/v1"},
        "gemini":   {"name": "Google Gemini (free tier)",      "model": "gemini-2.0-flash","endpoint": "https://generativelanguage.googleapis.com/v1beta"},
    }
    prov_list = list(providers.keys())
    for i, k in enumerate(prov_list, 1):
        print(f"    {i}) {providers[k]['name']}")
    p_choice = input(f"  Choice [1]: ").strip()
    p_idx = int(p_choice) - 1 if p_choice.isdigit() and 0 < int(p_choice) <= len(prov_list) else 0
    provider = prov_list[p_idx]
    prov = providers[provider]
    print(f"  Model: {prov['model']}\n")

    # Step 4: API key (if needed)
    api_key = ""
    if provider != "ollama":
        api_key = ask(f"Enter your {provider} API key")
        print()

    # Step 5: Extra tools
    print("  Extra capabilities (optional, may need install):")
    extras = {}
    extras['browser'] = input("  Enable web browser (Playwright)? [y/N]: ").strip().lower() == 'y'
    extras['vision'] = input("  Enable image analysis? [y/N]: ").strip().lower() == 'y'

    # Generate config
    tools_enabled = {t: True for t in spec['tools']}
    tools_enabled['web_browser'] = extras['browser']

    config = {
        "agent": {
            "name": f"{name}'s Agent",
            "specialty": specialty,
            "description": spec['desc'],
            "system_prompt": spec['system_prompt']
        },
        "model": {
            "provider": provider,
            "model": prov['model'],
            "endpoint": prov['endpoint'],
            "api_key": api_key,
            "max_tokens": 8192,
            "temperature": 0.7
        },
        "tools": tools_enabled,
        "behavior": {
            "auto_compact": True,
            "max_tool_calls": 50,
            "verbose": False,
            "interactive": True
        }
    }

    # Write config
    INSTALL_DIR.mkdir(parents=True, exist_ok=True)
    try:
        import yaml
        with open(CONFIG_PATH, 'w') as f:
            yaml.dump(config, f, default_flow_style=False)
    except ImportError:
        import json
        with open(CONFIG_PATH.replace('.yaml', '.json'), 'w') as f:
            json.dump(config, f, indent=2)

    print(f"  ✅ Configuration saved to {CONFIG_PATH}\n")

    # Step 6: Install dependencies
    print("  Installing dependencies...")
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "pyyaml", "requests"],
                      capture_output=True, timeout=60)
        print("  ✅ Core dependencies installed")
    except:
        print("  ⚠️  Some dependencies failed (you can install manually)")

    if extras['browser']:
        print("  Installing Playwright...")
        try:
            subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "playwright"], capture_output=True, timeout=60)
            subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], capture_output=True, timeout=120)
            print("  ✅ Playwright installed")
        except:
            print("  ⚠️  Playwright install failed (run manually: pip install playwright && playwright install chromium)")

    # Summary
    print(f"""
  ═══════════════════════════════════════
  ✅ Setup Complete!
  ═══════════════════════════════════════

  👤 {name}  |  {spec['emoji']} {spec['name']}  |  🧠 {prov['model']}

  Usage:
    cd ~/hayula-agents
    python3 hayula_agents.py \"your task here\"

  Run setup again anytime:
    python3 setup_wizard.py
  ═══════════════════════════════════════
    """)

if __name__ == "__main__":
    main()
