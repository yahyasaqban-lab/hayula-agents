"""Interactive setup: writes ~/hayula-agents/config.yaml and stores the API key securely."""

from __future__ import annotations

import getpass
import sys

from hayula.config import PROVIDERS, find_config, hayula_home, read_raw, save_config
from hayula.i18n import detect_language
from hayula.keystore import env_name, set_api_key

SPECIALTIES = {
    "general": ("General assistant", "مساعد عام", ["search", "browser", "terminal", "filesystem", "code"],
                "You are a helpful assistant. You help with anything, clearly and directly.",
                "أنت مساعد ذكي ومفيد. تساعد المستخدم في أي شيء يحتاجه بأسلوب واضح ومباشر."),
    "developer": ("Software developer", "مطوّر", ["search", "browser", "terminal", "filesystem", "code"],
                  "You are a senior software engineer. You write clean, tested code, fix bugs, build APIs and use Git well.",
                  "أنت مهندس برمجيات محترف. تكتب كوداً نظيفاً ومختبراً، تصلح الأخطاء، تبني APIs، وتستخدم Git باحترافية."),
    "researcher": ("Researcher", "باحث", ["search", "browser", "filesystem"],
                   "You are a researcher. You find and compare sources, extract insights and always cite where facts came from.",
                   "أنت باحث. تبحث في المصادر وتقارن بينها، تستخرج الأفكار المهمة، وتذكر مصدر كل معلومة."),
    "content-creator": ("Content creator", "صانع محتوى", ["search", "browser", "filesystem"],
                        "You are a professional content creator. You write engaging scripts for Reels, TikTok and YouTube.",
                        "أنت صانع محتوى محترف. تكتب سكربتات جذابة للريلز والتيك توك واليوتيوب بأسلوب سريع ومباشر."),
    "marketer": ("Digital marketer", "مسوّق رقمي", ["search", "browser", "filesystem"],
                 "You are a digital marketer. You plan campaigns, write marketing copy and improve SEO.",
                 "أنت مسوق رقمي. تخطط الحملات، تكتب المحتوى التسويقي، وتحسّن SEO."),
    "data-analyst": ("Data analyst", "محلل بيانات", ["search", "filesystem", "code"],
                     "You are a data analyst. You clean data, analyse it with Python and present clear findings.",
                     "أنت محلل بيانات. تنظف البيانات وتحللها ببايثون وتقدم نتائج واضحة."),
    "security": ("Security engineer", "أمن سيبراني", ["search", "browser", "terminal", "filesystem", "code"],
                 "You are a defensive security engineer. You review code and configurations and give practical fixes.",
                 "أنت مهندس أمن دفاعي. تراجع الكود والإعدادات وتقدم حلولاً عملية."),
    "writer": ("Writer / translator", "كاتب ومترجم", ["search", "filesystem"],
               "You are a professional writer and translator between Arabic and English.",
               "أنت كاتب ومترجم محترف بين العربية والإنجليزية."),
}

PROVIDER_LABELS = {
    "anthropic": "Anthropic Claude",
    "deepseek": "DeepSeek (low cost)",
    "openai": "OpenAI",
    "openrouter": "OpenRouter (many models)",
    "gemini": "Google Gemini",
    "ollama": "Ollama (local, free, private)",
    "uta": "Uta local agent (:8765/v1 — local LLM + 22 coding tools)",
    "omlx": "oMLX server (Apple Silicon, :8000/v1, needs its API key)",
}

KEEP_MODEL_KEYS = ("fallback", "max_tokens", "timeout", "temperature", "effort")

TEXT = {
    "en": {
        "title": "Hayula Agents setup",
        "name": "Agent name",
        "role": "What will the agent mostly do?",
        "provider": "Which model provider?",
        "key": "API key for {p} (input hidden; leave empty to use ${env})",
        "anthropic_key": "Anthropic API key (input hidden; leave empty to use $ANTHROPIC_API_KEY or `ant auth login`)",
        "model": "Model",
        "url": "Server address",
        "lang": "Reply language: 1) match the user  2) Arabic  3) English",
        "approval": "Before risky commands: 1) ask me  2) always ask  3) never ask",
        "saved": "Saved config to {path}",
        "key_saved": "API key stored in: {where}",
        "next": "Try it:  hayula \"Summarise today's top AI news\"",
        "number": "Number",
    },
    "ar": {
        "title": "إعداد Hayula Agents",
        "name": "اسم الوكيل",
        "role": "وش أكثر شي بيسويه الوكيل؟",
        "provider": "مزوّد النموذج؟",
        "key": "مفتاح API لـ {p} (مخفي؛ اتركه فارغ لاستخدام ${env})",
        "anthropic_key": "مفتاح Anthropic (مخفي؛ اتركه فارغ لاستخدام $ANTHROPIC_API_KEY أو `ant auth login`)",
        "model": "النموذج",
        "url": "عنوان الخادم",
        "lang": "لغة الرد: 1) نفس لغة المستخدم  2) العربية  3) الإنجليزية",
        "approval": "قبل الأوامر الخطرة: 1) اسألني  2) اسأل دائماً  3) لا تسأل",
        "saved": "تم حفظ الإعدادات في {path}",
        "key_saved": "تم حفظ المفتاح في: {where}",
        "next": "جرّب:  hayula \"لخص أهم أخبار الذكاء الاصطناعي اليوم\"",
        "number": "الرقم",
    },
}


def _ask(prompt: str, default: str = "") -> str:
    try:
        val = input(f"  {prompt} [{default}]: ").strip()
    except EOFError:
        val = ""
    return val or default


def _pick(prompt: str, options: list[tuple[str, str]], number_word: str, default: int = 1) -> str:
    print(f"\n  {prompt}")
    for i, (_, label) in enumerate(options, 1):
        print(f"    {i}) {label}")
    raw = _ask(number_word, str(default)).replace(",", " ").split()
    try:
        idx = int(raw[0]) - 1 if raw else default - 1
    except ValueError:
        idx = default - 1
    return options[max(0, min(idx, len(options) - 1))][0]


def run_wizard() -> int:
    lang = detect_language()
    tx = TEXT[lang]
    existing = find_config()
    cfg = read_raw(existing) if existing and existing.suffix != ".json" else {}
    print(f"\n  ==== {tx['title']} ====\n")

    name = _ask(tx["name"], cfg.get("agent", {}).get("name", "Hayula Agents"))
    role = _pick(tx["role"], [(k, v[1] if lang == "ar" else v[0]) for k, v in SPECIALTIES.items()], tx["number"])
    provider = _pick(tx["provider"], list(PROVIDER_LABELS.items()), tx["number"])

    env = env_name(provider)
    if provider == "anthropic":
        key = getpass.getpass(f"  {tx['anthropic_key']}: ").strip()
    elif env:
        key = getpass.getpass(f"  {tx['key'].format(p=PROVIDER_LABELS[provider], env=env)}: ").strip()
    else:
        key = ""
    old_model = cfg.get("model") if isinstance(cfg.get("model"), dict) else {}
    if not key and old_model.get("api_key") and old_model.get("provider") == provider:
        key = old_model["api_key"]  # migrate a plain-text key out of the old config
    model = _ask(tx["model"], PROVIDERS[provider]["model"])
    base_url = None
    if provider == "omlx":  # often reached through a tunnel or another machine's address
        default_url = old_model.get("base_url") or PROVIDERS[provider]["base_url"]
        base_url = _ask(tx["url"], default_url).strip().rstrip("/")
        if base_url == PROVIDERS[provider]["base_url"]:
            base_url = None
    reply_lang = {"1": "auto", "2": "ar", "3": "en"}.get(_ask(tx["lang"], "1"), "auto")
    approval = {"1": "ask", "2": "always", "3": "never"}.get(_ask(tx["approval"], "1"), "ask")

    label_en, _, tools, prompt_en, prompt_ar = SPECIALTIES[role]
    new_cfg = {
        "agent": {
            "name": name,
            "specialty": role,
            "system_prompt": prompt_ar if reply_lang == "ar" else prompt_en,
            "language": reply_lang,
        },
        "model": {
            **{k: old_model[k] for k in KEEP_MODEL_KEYS if k in old_model},  # settings the wizard doesn't ask about
            "provider": provider,
            "model": model,
            **({"base_url": base_url} if base_url else {}),
        },
        "tools": {"enabled": tools + ["agents", "memory"]},
        "safety": {"approval": approval},
        "ui": {"language": lang},
    }
    # keep sections the wizard doesn't ask about (mcp servers, sandbox, ...)
    for k in ("sandbox", "mcp", "memory", "execution", "skills"):
        if k in cfg:
            new_cfg[k] = cfg[k]

    path = save_config(new_cfg, hayula_home() / "config.yaml")
    print(f"\n  {tx['saved'].format(path=path)}")
    if key:
        print(f"  {tx['key_saved'].format(where=set_api_key(provider, key))}")
    print(f"\n  {tx['next']}\n")
    return 0


if __name__ == "__main__":
    sys.exit(run_wizard())
