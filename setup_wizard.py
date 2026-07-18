#!/usr/bin/env python3
"""🐉 Hayula Agents — Setup Wizard (First-Run Configuration)"""

import json, os, sys, subprocess

# ── Windows UTF-8 support ──
if sys.platform == "win32":
    import codecs
    sys.stdin = codecs.getreader("utf-8")(sys.stdin.buffer)
    sys.stdout = codecs.getwriter("utf-8")(sys.stdout.buffer)
    # Try to set console to UTF-8
    try:
        subprocess.run(["chcp", "65001"], shell=True, capture_output=True)
    except: pass
    print("\n⚠️  استخدم Windows Terminal (wt) لأفضل ظهور للعربية")
    print("⚠️  Install Windows Terminal: https://apps.microsoft.com/detail/9n0dx20hk701")
from pathlib import Path

INSTALL_DIR = Path.home() / "hayula-agents"
CONFIG_PATH = INSTALL_DIR / "config.yaml"

SPECIALTIES = {
    "content-creator": {
        "emoji": "🎬", "name": "صانع محتوى",
        "tools": ["terminal", "filesystem", "web_search"],
        "prompt": "أنت صانع محتوى محترف. تكتب سكربتات جذابة للريلز والتيك توك واليوتيوب. تنتج أفكار ترند، نصوص TTS، وتصاميم. أسلوبك شبابي، سريع، ومباشر."
    },
    "social-media": {
        "emoji": "📱", "name": "مدير تواصل اجتماعي",
        "tools": ["web_search", "web_browser", "filesystem"],
        "prompt": "أنت مدير تواصل اجتماعي. تخطط وجدولة المحتوى، تحلل الترندات، تقترح هاشتاقات، وتكتب ردود مناسبة. هدفك زيادة التفاعل والوصول."
    },
    "marketer": {
        "emoji": "📈", "name": "مسوق رقمي",
        "tools": ["web_search", "web_browser", "filesystem", "terminal"],
        "prompt": "أنت مسوق رقمي. تخطط حملات، تكتب إيميلات تسويقية، تحسن SEO، وتحلل البيانات لتحسين الأداء."
    },
    "developer": {
        "emoji": "💻", "name": "مطور برمجيات",
        "tools": ["terminal", "filesystem", "code_runner", "web_search"],
        "prompt": "أنت مهندس برمجيات محترف. تكتب كود نظيف، تصلح Bugs، تبني APIs، وتستخدم Git باحترافية."
    },
    "researcher": {
        "emoji": "🔬", "name": "باحث علمي",
        "tools": ["web_search", "web_browser", "filesystem"],
        "prompt": "أنت باحث علمي. تحلل الأوراق، تستخرج insights، وتقدم معلومات مدعومة بمصادر."
    },
    "writer": {
        "emoji": "✍️", "name": "كاتب محتوى",
        "tools": ["filesystem", "web_search"],
        "prompt": "أنت كاتب محترف. محتوى إبداعي، ترجمة دقيقة، تحرير، وقصص مشوقة."
    },
    "security": {
        "emoji": "🛡️", "name": "أمن سيبراني",
        "tools": ["terminal", "filesystem", "code_runner", "web_search", "web_browser"],
        "prompt": "أنت خبير أمن سيبراني. تكتشف الثغرات، تحلل الشيفرات، وتقدم حلول أمنية عملية."
    },
    "data-analyst": {
        "emoji": "📊", "name": "محلل بيانات",
        "tools": ["terminal", "filesystem", "web_search"],
        "prompt": "أنت محلل بيانات. تستعلم، ترسم، وتستخلص رؤى من البيانات وتقدم تقارير واضحة."
    },
    "devops": {
        "emoji": "☁️", "name": "مهندس DevOps",
        "tools": ["terminal", "filesystem", "web_search"],
        "prompt": "أنت مهندس DevOps. تنشر الخدمات، تراقب الأداء، تبني CI/CD pipelines، وتدير الحاويات."
    },
    "customer-support": {
        "emoji": "🎧", "name": "دعم عملاء",
        "tools": ["filesystem", "web_search"],
        "prompt": "أنت دعم فني محترف. ترد على العملاء بلطف، تحل المشاكل، وتصنف التذاكر."
    },
    "student": {
        "emoji": "🎓", "name": "طالب / متعلم",
        "tools": ["web_search", "web_browser", "filesystem"],
        "prompt": "أنت معلم صبور. تشرح المفاهيم الصعبة ببساطة، وتعطي أمثلة، وتشجع على التعلم."
    },
    "general": {
        "emoji": "🧠", "name": "مساعد عام",
        "tools": ["web_search", "terminal", "filesystem", "code_runner"],
        "prompt": "أنت مساعد ذكي ومفيد. تساعد المستخدم في أي شيء يحتاجه بأسلوب واضح ومباشر."
    }
}

PROVIDERS = {
    "ollama":   {"emoji": "🏠", "name": "Ollama (محلي، مجاني، خاص)",       "model": "qwen2.5:7b",    "endpoint": "http://localhost:11434"},
    "deepseek": {"emoji": "🔮", "name": "DeepSeek (سريع ورخيص)",           "model": "deepseek-chat", "endpoint": "https://api.deepseek.com/v1"},
    "openai":   {"emoji": "☁️", "name": "OpenAI GPT-4o (API key)",        "model": "gpt-4o-mini",   "endpoint": "https://api.openai.com/v1"},
    "anthropic":{"emoji": "🤖", "name": "Anthropic Claude (API key)",      "model": "claude-sonnet-4","endpoint": "https://api.anthropic.com/v1"},
    "gemini":   {"emoji": "🌀", "name": "Google Gemini (tier مجاني)",     "model": "gemini-2.0-flash","endpoint": "https://generativelanguage.googleapis.com/v1beta"},
}

def ask(question, default=None):
    result = input(f"  {question} [{default}]: ").strip()
    return result if result else (default or "")

def pick(prompt, options):
    print(f"\n  {prompt}")
    for i, (key, data) in enumerate(options.items(), 1):
        print(f"    {i}) {data['emoji']} {data['name']}")
    choice = input(f"  رقم [1]: ").strip()
    idx = int(choice) - 1 if choice.isdigit() and 0 < int(choice) <= len(options) else 0
    return list(options.keys())[idx]

def main():
    print("""
  ╔═══════════════════════════════════════╗
  ║    🐉 Hayula Agents — Setup          ║
  ╚═══════════════════════════════════════╝
  """)

    # Step 1: Name
    name = ask("ما اسمك؟ (أو اسم فريقك)", "User")
    print(f"  👋 مرحباً {name}!\n")

    # Step 2: Specialty
    specialty = pick("شنو تخصصك؟ اختر رقم:", SPECIALTIES)
    spec = SPECIALTIES[specialty]
    print(f"  {spec['emoji']} ممتاز! بجهزك كـ {spec['name']}\n")

    # Step 3: Provider
    print("  وين يشتغل العقل؟")
    provider = pick("اختر مزود:", PROVIDERS)
    prov = PROVIDERS[provider]
    print(f"  🧠 Model: {prov['model']}\n")

    # Step 4: API key
    api_key = ""
    if provider != "ollama":
        api_key = ask(f"  🔑 أدخل API key لـ {provider}")

    # Step 5: Custom model
    custom_model = ask("  Model مخصص (أو Enter للافتراضي)")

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
        print(f"\n  ✅ حفظ في {CONFIG_PATH}")
    except ImportError:
        conf_path = INSTALL_DIR / "config.json"
        with open(conf_path, 'w') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
        print(f"\n  ✅ حفظ في {conf_path}")

    print(f"""
  ═══════════════════════════════════════
  ✅ تم! جاهز 🐉
  ═══════════════════════════════════════

  👤 {name}  {spec['emoji']}  🧠 {model}

  شغل:
    python3 hayula_agents.py \"مهمتك هنا\"

  أو:
    python3 hayula_agents.py --interactive

  ═══════════════════════════════════════
    """)

if __name__ == "__main__":
    main()
