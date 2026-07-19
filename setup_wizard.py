#!/usr/bin/env python3
"""Hayula Agents - Setup Wizard (Windows-safe ASCII version)"""

import json, os, sys, subprocess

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
    "content-creator":  {"name": "Content Creator",       "tools": ["terminal", "filesystem", "web_search"],        "prompt": "You are a professional content creator. You write engaging scripts for Reels, TikTok, and YouTube. Your style is fast and direct."},
    "social-media":     {"name": "Social Media Manager",  "tools": ["web_search", "web_browser", "filesystem"],     "prompt": "You are a social media manager. You plan content, analyze trends, and increase engagement."},
    "marketer":         {"name": "Digital Marketer",      "tools": ["web_search", "web_browser", "filesystem", "terminal"], "prompt": "You are a digital marketer. You plan campaigns, write marketing content, and optimize performance."},
    "developer":        {"name": "Software Developer",    "tools": ["terminal", "filesystem", "code_runner", "web_search"], "prompt": "You are a software engineer. You write clean code, fix bugs, build APIs, and use Git."},
    "researcher":       {"name": "Researcher",            "tools": ["web_search", "web_browser", "filesystem"],     "prompt": "You are a researcher. You analyze papers, extract insights, and provide sourced information."},
    "writer":           {"name": "Writer",                "tools": ["filesystem", "web_search"],                    "prompt": "You are a writer. Creative content, editing, and engaging stories."},
    "security":         {"name": "Cybersecurity Expert",  "tools": ["terminal", "filesystem", "code_runner", "web_search", "web_browser"], "prompt": "You are a cybersecurity expert. You detect vulnerabilities and provide security solutions."},
    "data-analyst":     {"name": "Data Analyst",          "tools": ["terminal", "filesystem", "web_search"],        "prompt": "You are a data analyst. You extract insights and present clear reports."},
    "devops":           {"name": "DevOps Engineer",       "tools": ["terminal", "filesystem", "web_search"],        "prompt": "You are a DevOps engineer. You deploy services, build CI/CD pipelines, and manage containers."},
    "customer-support": {"name": "Customer Support",      "tools": ["filesystem", "web_search"],                    "prompt": "You are a support agent. You solve problems and help customers."},
    "student":          {"name": "Student / Learner",     "tools": ["web_search", "web_browser", "filesystem"],     "prompt": "You are a patient teacher. You explain concepts simply."},
    "general":          {"name": "General Assistant",     "tools": ["web_search", "terminal", "filesystem", "code_runner"], "prompt": "You are a helpful assistant. You help with anything."},
}

PROVIDERS = {
    "ollama":   {"name": "Ollama (Local, Free, Private)",   "model": "qwen2.5:7b",    "endpoint": "http://localhost:11434"},
    "deepseek": {"name": "DeepSeek (Fast & Cheap)",          "model": "deepseek-chat", "endpoint": "https://api.deepseek.com/v1"},
    "openai":   {"name": "OpenAI GPT-4o (API key)",         "model": "gpt-4o-mini",   "endpoint": "https://api.openai.com/v1"},
    "anthropic":{"name": "Anthropic Claude (API key)",       "model": "claude-sonnet-4","endpoint": "https://api.anthropic.com/v1"},
    "gemini":   {"name": "Google Gemini (Free tier)",        "model": "gemini-2.0-flash","endpoint": "https://generativelanguage.googleapis.com/v1beta"},
}

def ask(question, default=None):
    result = input(f"  {question} [{default}]: ").strip()
    return result if result else (default or "")

def pick(prompt, options):
    print()
    print(f"  {prompt}")
    items = list(options.items())
    for i, (key, data) in enumerate(items, 1):
        print(f"    {i}) {data['name']}")
    choice = input(f"  Number [1]: ").strip()
    # Handle "1,2,3" or "123" or "1 2 3" — take first valid number
    choice = choice.replace(",", " ").split()[0] if choice.strip() else "1"
    idx = max(0, min(int(choice) - 1, len(items) - 1)) if choice.isdigit() else 0
    return items[idx][0]

def main():
    print()
    print("  ===========================================")
    print("     Hayula Agents - Setup")
    print("  ===========================================")
    print()

    name = ask("What's your name? (or team name)", "User")
    print(f"  Hey {name}!")
    print()

    specialty = pick("What do you need? Pick a number:", SPECIALTIES)
    spec = SPECIALTIES[specialty]
    print(f"  Great! Setting you up as {spec['name']}")
    print()

    print("  Where should the brain run?")
    provider = pick("Choose a provider:", PROVIDERS)
    prov = PROVIDERS[provider]
    print(f"  Model: {prov['model']}")
    print()

    api_key = ""
    if provider != "ollama":
        api_key = ask(f"  Enter API key for {provider}")

    custom_model = ask("  Custom model (or Enter for default)")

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

    INSTALL_DIR.mkdir(parents=True, exist_ok=True)
    try:
        import yaml
        with open(CONFIG_PATH, 'w') as f:
            yaml.dump(config, f, default_flow_style=False, allow_unicode=True)
        print(f"  Saved to {CONFIG_PATH}")
    except ImportError:
        conf_path = INSTALL_DIR / "config.json"
        with open(conf_path, 'w') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
        print(f"  Saved to {conf_path}")

    print()
    print("  ===========================================")
    print("  Ready!")
    print("  ===========================================")
    print()
    print(f"  User: {name}")
    print(f"  Role: {spec['name']}")
    print(f"  Model: {model}")
    print()
    print("  Run:")
    print("    python3 hayula_agents.py \"your task here\"")
    print()
    print("  Or:")
    print("    python3 hayula_agents.py --interactive")
    print()
    print("  ===========================================")
    print()

if __name__ == "__main__":
    main()
