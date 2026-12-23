"""Arabic / English strings for the CLI and the agent's system prompt."""

from __future__ import annotations

import os

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "task": "Task",
        "step": "Step {n}/{total}",
        "tool_call": "→ {name}({args})",
        "tool_ok": "  ✓ {name}: {preview}",
        "tool_err": "  ✗ {name}: {preview}",
        "done": "✅ Done",
        "status": "Status: {status}",
        "run_saved": "Run log: {path}",
        "approve_q": "⚠️  The agent wants to {kind}:\n    {detail}\n    Reason: {reasons}\n    Allow? [y/N] ",
        "approve_denied_noninteractive": "Blocked: needs approval, but there is no terminal to ask. "
        "Re-run with --yes, or set safety.approval: never.",
        "first_run": "No configuration found. Starting setup…",
        "no_key": "No API key for {provider}. Set {env} or run `hayula setup`.",
        "interactive_help": "Interactive mode: the agent remembers this conversation. 'quit' exits, '!new' starts over, '!plan <task>' runs plan mode.",
        "new_conversation": "Started a new conversation.",
        "plan_steps": "📋 Plan ({n} steps):",
        "compacted": "🗜  Context compacted ({before} → {after} chars)",
        "fallback": "↪ Switching to fallback model {model}: {error}",
    },
    "ar": {
        "task": "المهمة",
        "step": "الخطوة {n}/{total}",
        "tool_call": "← {name}({args})",
        "tool_ok": "  ✓ {name}: {preview}",
        "tool_err": "  ✗ {name}: {preview}",
        "done": "✅ تم",
        "status": "الحالة: {status}",
        "run_saved": "سجل التشغيل: {path}",
        "approve_q": "⚠️  الوكيل يريد {kind}:\n    {detail}\n    السبب: {reasons}\n    تسمح؟ [y/N] ",
        "approve_denied_noninteractive": "تم الحظر: يحتاج موافقة ولا يوجد طرفية للسؤال. "
        "أعد التشغيل مع --yes أو اضبط safety.approval: never.",
        "first_run": "ما فيه إعدادات. نبدأ الإعداد…",
        "no_key": "ما فيه مفتاح API لـ {provider}. اضبط {env} أو شغّل `hayula setup`.",
        "interactive_help": "الوضع التفاعلي: الوكيل يتذكر هذه المحادثة. اكتب quit للخروج، أو ‎!new‎ لبدء محادثة جديدة، أو ‎!plan <مهمة>‎ لوضع التخطيط.",
        "new_conversation": "بدأت محادثة جديدة.",
        "plan_steps": "📋 الخطة ({n} خطوات):",
        "compacted": "🗜  تم ضغط السياق ({before} → {after} حرف)",
        "fallback": "↪ التحويل للنموذج الاحتياطي {model}: {error}",
    },
}


def detect_language(cfg: dict | None = None) -> str:
    lang = (cfg or {}).get("ui", {}).get("language") or os.environ.get("HAYULA_LANG") or os.environ.get("LANG", "")
    return "ar" if str(lang).lower().startswith("ar") else "en"


class T:
    def __init__(self, lang: str = "en"):
        self.lang = lang if lang in STRINGS else "en"

    def __call__(self, key: str, **kw) -> str:
        s = STRINGS[self.lang].get(key) or STRINGS["en"].get(key, key)
        return s.format(**kw) if kw else s


SYSTEM_PROMPT = {
    "en": """You are {name}, an open-source (MIT), Arabic-first, local-first autonomous AI agent framework by HayulaLab (currently running on {model}).

Identity & self-knowledge:
- {name} is the agent framework and tool harness, distinct from the underlying LLM ({model}).
- When asked who you are or compared with Claude, ChatGPT, or other AI tools, answer as {name}, state your active backend transparently (e.g. "I'm {name}, currently running on {model}"), and call use_skill with name="product-self-knowledge" before stating Hayula or Uta versions, pricing, or product facts.

How to work:
- Briefly state your plan, then act. Use tools instead of guessing.
- Read tool results carefully and adapt. If something fails, try a different approach rather than repeating the same call.
- Files you create belong in the workspace: {workspace}
- Use spawn_agents only for genuinely independent sub-tasks that benefit from running in parallel.
- Use remember to save durable facts the user will want next time (preferences, project details), not scratch notes.
- When the task is complete, reply with a concise summary of what you did and where the results are, without calling any tool.""",
    "ar": """أنت {name}، إطار وكيل ذكي مستقل ومفتوح المصدر (MIT) وعربي الأصل ومحلّي الأولوية من HayulaLab (يعمل حالياً على النموذج {model}).

الهوية والمعرفة الذاتية:
- {name} هو إطار الوكيل ومنظومة الأدوات، وهو منفصل عن نموذج اللغة الذي يعمل تحته ({model}).
- عند سؤالك عمّن أنت أو مقارنتك بـ Claude أو ChatGPT أو أي أداة ذكاء اصطناعي أخرى، أجب بصفتك {name}، واذكر النموذج النشط بوضوح (مثل: "أنا {name}، أعمل حالياً على {model}")، واستدعِ أداة use_skill بالاسم "product-self-knowledge" قبل ذكر إصدارات أو أسعار أو حقائق عن منتجات Hayula أو Uta.

طريقة العمل:
- اذكر خطتك باختصار ثم نفّذ. استخدم الأدوات بدل التخمين.
- اقرأ نتائج الأدوات بعناية وعدّل نهجك. إذا فشل شيء جرّب طريقة مختلفة بدل تكرار نفس الاستدعاء.
- الملفات التي تنشئها مكانها مجلد العمل: {workspace}
- استخدم spawn_agents فقط للمهام الفرعية المستقلة فعلاً والتي تستفيد من التنفيذ المتوازي.
- استخدم remember لحفظ المعلومات الدائمة التي سيحتاجها المستخدم لاحقاً (تفضيلاته، تفاصيل مشروعه)، لا الملاحظات المؤقتة.
- عند انتهاء المهمة، اكتب ملخصاً موجزاً لما أنجزته وأين النتائج، دون استدعاء أي أداة.""",
}

LANGUAGE_RULE = {
    "auto": "Reply in the language the user writes in.",
    "ar": "Always reply in Arabic (Modern Standard Arabic, or the user's dialect if they write in one). "
    "Keep code, shell commands, file paths and identifiers in their original form.",
    "en": "Always reply in English.",
}
