"""Hayula Video Studio — local-first programmatic video, 3D code-cinema, montage & HyperFrames engine.

Capabilities:
- Environment diagnostics (`doctor`) for FFmpeg, Chromium/Playwright, HyperFrames, TTS, Whisper & optional AI hooks
- Template gallery & project scaffolding (`motion-promo-ar`, `motion-promo-en`, `social-short-9x16`,
  `cinema-3d-scene`, `montage-project`, `hyperframes-starter`) with single-line editable `settings.js`
- Deterministic frame-by-frame HTML/CSS/GSAP/Canvas/Three.js renderer (Playwright + FFmpeg) and
  first-class HyperFrames CLI integration (`npx hyperframes render`)
- Look-test still rendering before committing to full MP4 renders
- Montage engine: ffprobe inspection, silence detection, auto-cut dead air, filmstrip contact-sheet generation,
  declarative `edit_plan.json` assembly (cuts, xfade transitions, color grading, captions, overlays, ducked audio)
- Optional AI media hooks (local edge-tts / piper / faster-whisper, or cloud Gemini / ElevenLabs / OpenAI when keys exist)
- Automated video QA verification (stream/codec check, duration/resolution tolerance, motion delta check)
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

# ---------------------------------------------------------------------------
# Constants & aspect-ratio presets
# ---------------------------------------------------------------------------

ASPECT_PRESETS: dict[str, tuple[int, int]] = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "4k": (3840, 2160),
    "720p": (1280, 720),
}

COLOR_GRADE_FILTERS: dict[str, str] = {
    "none": "",
    "cinematic": "eq=contrast=1.08:brightness=-0.02:saturation=1.08,curves=b='0/0.03 0.5/0.48 1/0.95'",
    "warm": "colorbalance=rs=0.06:gs=0.02:bs=-0.06,eq=contrast=1.05:saturation=1.10",
    "teal-orange": "colorbalance=rs=-0.05:gs=0.02:bs=0.08:rh=0.08:gh=0.01:bh=-0.06,eq=contrast=1.09:saturation=1.12",
    "vivid": "eq=contrast=1.10:saturation=1.24:brightness=0.01",
    "noir": "hue=s=0,eq=contrast=1.22:brightness=-0.03",
    "hayula-dark": "colorbalance=rs=-0.04:gs=0.05:bs=0.06,eq=contrast=1.12:brightness=-0.03:saturation=1.08",
}

PROJECT_NAME_RE = re.compile(r"^[a-zA-Z0-9\u0600-\u06FF][a-zA-Z0-9\u0600-\u06FF _-]{0,63}$")

TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "motion-promo-ar",
        "name": "موشن جرافيك عربي (RTL)",
        "name_en": "Arabic RTL Motion Promo",
        "category": "motion-graphics",
        "default_aspect": "16:9",
        "default_lang": "ar",
        "duration": 10.0,
        "fps": 30,
        "description": "فيديو تعريفي متحرك بالعربية مع تايبوغرافي ديناميكي وبطاقات وإحصائيات وهوية هيولى.",
        "description_en": "Arabic RTL kinetic typography promo with animated metric cards, mock UI and Hayula dark/mint aesthetic.",
    },
    {
        "id": "motion-promo-en",
        "name": "موشن جرافيك إنجليزي (Launch Promo)",
        "name_en": "Product Launch Motion Promo",
        "category": "motion-graphics",
        "default_aspect": "16:9",
        "default_lang": "en",
        "duration": 10.0,
        "fps": 30,
        "description": "فيديو إطلاق منتج بتحريك نصوص وواجهات وإحصائيات وإعدادات settings.js قابلة للتعديل بسطر واحد.",
        "description_en": "Editorial launch video with animated headlines, product mockups, KPIs and single-line settings.js editing.",
    },
    {
        "id": "social-short-9x16",
        "name": "شورتس / ريلز عمودي (9:16)",
        "name_en": "Vertical Social Short (9:16)",
        "category": "motion-graphics",
        "default_aspect": "9:16",
        "default_lang": "ar",
        "duration": 12.0,
        "fps": 30,
        "description": "قالب سريع للريلز والتيك توك والشورتس مع خطّاف افتتاحي ونقاط بصرية وكابشن بارز.",
        "description_en": "Fast-paced vertical Reels/Shorts/TikTok template with hook, 3 animated visual beats and bold captions.",
    },
    {
        "id": "cinema-3d-scene",
        "name": "فيلم 3D بالكود (بدون Blender)",
        "name_en": "Code-Only 3D Cinema (No Blender)",
        "category": "3d-cinema",
        "default_aspect": "16:9",
        "default_lang": "ar",
        "duration": 10.0,
        "fps": 30,
        "description": "مشهد ثلاثي الأبعاد كامل بالكود (Canvas/WebGL 3D) مع إضاءة وحركة كاميرا سينمائية ومعاينة Look-Test.",
        "description_en": "Pure-code 3D animated scene with procedural geometry, cinematic lighting, camera dolly and look-test stills.",
    },
    {
        "id": "montage-project",
        "name": "مشروع مونتاج وتقطيع فيديو",
        "name_en": "Footage Montage & Auto-Cut",
        "category": "montage",
        "default_aspect": "16:9",
        "default_lang": "ar",
        "duration": 15.0,
        "fps": 30,
        "description": "مساحة عمل للمونتاج: قص الصمت تلقائياً، تلوين، ترجمة متزامنة، وبطاقات موشن جرافيك فوق اللقطات.",
        "description_en": "Montage workspace with declarative edit_plan.json, silence auto-cut, color grading, captions and HTML overlays.",
    },
    {
        "id": "hyperframes-starter",
        "name": "قالب HyperFrames (HTML + GSAP)",
        "name_en": "HyperFrames Starter (HTML + GSAP)",
        "category": "hyperframes",
        "default_aspect": "16:9",
        "default_lang": "en",
        "duration": 8.0,
        "fps": 30,
        "description": "تكوين متوافق 100% مع HeyGen HyperFrames (data-composition-id + GSAP) يعمل محلياً أو عبر HyperFrames CLI.",
        "description_en": "HeyGen HyperFrames-compatible composition (data-composition-id + seekable timeline) with local fallback renderer.",
    },
]

TEMPLATE_MAP: dict[str, dict[str, Any]] = {t["id"]: t for t in TEMPLATES}


# ---------------------------------------------------------------------------
# Environment Diagnostics (`doctor`)
# ---------------------------------------------------------------------------


def _which_cmd(names: list[str]) -> str | None:
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def _cmd_version(cmd: list[str], timeout: int = 5) -> str | None:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        out = (r.stdout or r.stderr or "").strip().splitlines()
        return out[0][:120] if out else None
    except Exception:
        return None


def _check_python_module(mod: str) -> bool:
    try:
        __import__(mod)
        return True
    except Exception:
        return False


def doctor() -> dict[str, Any]:
    """Inspect available local rendering, montage, HyperFrames, and optional AI media tools."""
    ffmpeg_bin = _which_cmd(["ffmpeg"])
    ffprobe_bin = _which_cmd(["ffprobe"])
    node_bin = _which_cmd(["node"])
    npx_bin = _which_cmd(["npx"])
    hyperframes_bin = _which_cmd(["hyperframes"])
    chrome_bin = _which_cmd(["google-chrome", "chromium", "chromium-browser", "chrome"])
    playwright_ok = _check_python_module("playwright")
    pillow_ok = _check_python_module("PIL")
    edge_tts_bin = _which_cmd(["edge-tts"]) or (_check_python_module("edge_tts") and "python:edge_tts")
    piper_bin = _which_cmd(["piper"])
    whisper_bin = _which_cmd(["whisper", "faster-whisper"]) or (_check_python_module("faster_whisper") and "python:faster_whisper")
    blender_bin = _which_cmd(["blender"])

    ai_hooks = {
        "gemini": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")),
        "elevenlabs": bool(os.environ.get("ELEVENLABS_API_KEY")),
        "openai": bool(os.environ.get("OPENAI_API_KEY")),
        "heygen": bool(os.environ.get("HEYGEN_API_KEY")),
    }

    can_render_html = bool(ffmpeg_bin and (playwright_ok or hyperframes_bin))
    can_montage = bool(ffmpeg_bin and ffprobe_bin)

    recommendations: list[str] = []
    if not ffmpeg_bin:
        recommendations.append("Install FFmpeg (`sudo apt-get install ffmpeg` / `brew install ffmpeg` / `winget install Gyan.FFmpeg`).")
    if not playwright_ok:
        recommendations.append("Install Playwright (`pip install playwright && playwright install chromium`) for offline HTML/3D rendering.")
    if node_bin and not hyperframes_bin:
        recommendations.append("Optional: install HeyGen HyperFrames globally (`npm i -g hyperframes`) or run via `npx hyperframes`.")
    if not edge_tts_bin and not piper_bin and not ai_hooks["elevenlabs"]:
        recommendations.append("Optional: install `pip install edge-tts` for free high-quality Arabic & English voiceovers.")

    return {
        "ready": {
            "motion_graphics": can_render_html,
            "cinema_3d": can_render_html,
            "montage": can_montage,
            "hyperframes": bool(node_bin and npx_bin and ffmpeg_bin),
            "visual_qa": bool(ffprobe_bin and ffmpeg_bin),
        },
        "tools": {
            "ffmpeg": {"available": bool(ffmpeg_bin), "path": ffmpeg_bin, "version": _cmd_version([ffmpeg_bin, "-version"]) if ffmpeg_bin else None},
            "ffprobe": {"available": bool(ffprobe_bin), "path": ffprobe_bin},
            "playwright": {"available": playwright_ok},
            "chromium": {"available": bool(chrome_bin) or playwright_ok, "path": chrome_bin},
            "pillow": {"available": pillow_ok},
            "node": {"available": bool(node_bin), "path": node_bin, "version": _cmd_version([node_bin, "--version"]) if node_bin else None},
            "npx": {"available": bool(npx_bin), "path": npx_bin},
            "hyperframes": {"available": bool(hyperframes_bin), "path": hyperframes_bin, "npx_available": bool(npx_bin)},
            "edge_tts": {"available": bool(edge_tts_bin), "path": str(edge_tts_bin) if edge_tts_bin else None},
            "piper": {"available": bool(piper_bin), "path": piper_bin},
            "whisper": {"available": bool(whisper_bin), "path": str(whisper_bin) if whisper_bin else None},
            "blender": {"available": bool(blender_bin), "path": blender_bin},
        },
        "ai_hooks": ai_hooks,
        "recommendations": recommendations,
    }


# ---------------------------------------------------------------------------
# Template Content Builders
# ---------------------------------------------------------------------------


def _safe_project_slug(name: str) -> str:
    cleaned = re.sub(r"[^\w\u0600-\u06FF-]+", "-", name.strip()).strip("-_")
    if not cleaned:
        raise ValueError("Project name must contain letters or digits.")
    return cleaned[:64]


def _parse_aspect(aspect: str) -> tuple[int, int]:
    key = (aspect or "16:9").strip().lower()
    if key in ASPECT_PRESETS:
        return ASPECT_PRESETS[key]
    m = re.match(r"^(\d{3,4})x(\d{3,4})$", key)
    if m:
        w, h = int(m.group(1)), int(m.group(2))
        if 320 <= w <= 3840 and 320 <= h <= 3840:
            return (w - (w % 2), h - (h % 2))
    raise ValueError(f"Unsupported aspect ratio/resolution: {aspect!r}. Use 16:9, 9:16, 1:1, 4:5, 720p, 4k, or WxH.")


def _default_settings_js(template_id: str, lang: str, width: int, height: int, fps: int, duration: float, title: str, subtitle: str) -> str:
    is_ar = lang == "ar"
    default_title = title or ("هيولى استوديو الفيديو" if is_ar else "Hayula Video Studio")
    default_sub = subtitle or (
        "تصميم موشن جرافيك ومونتاج وأفلام 3D بالذكاء الاصطناعي بالكود"
        if is_ar else "AI Motion Graphics, 3D Code Cinema & Smart Montage — Locally Rendered"
    )
    if template_id == "cinema-3d-scene":
        return f"""// Hayula Video Studio — 3D Code Cinema Settings (edit any line & re-render)
window.HAYULA_SETTINGS = {{
  lang: {json.dumps(lang)},
  dir: {json.dumps("rtl" if is_ar else "ltr")},
  width: {width},
  height: {height},
  fps: {fps},
  duration: {duration},
  title: {json.dumps(default_title, ensure_ascii=False)},
  subtitle: {json.dumps(default_sub, ensure_ascii=False)},
  skyTop: "#050712",
  skyBottom: "#0e1b2c",
  accent: "#64FFDA",
  accentWarm: "#FFD166",
  cameraSpeed: 1.0,
  captions: [
    {{ start: 0.4, end: 3.6, text: {json.dumps(default_title, ensure_ascii=False)} }},
    {{ start: 4.0, end: 7.4, text: {json.dumps("مشهد ثلاثي الأبعاد بالكود — بدون Blender" if is_ar else "Cinematic 3D Rendered Purely From Code", ensure_ascii=False)} }},
    {{ start: 7.6, end: {max(duration - 0.3, 8.2):.1f}, text: {json.dumps("مدعوم بمحرك هيولى المحلي" if is_ar else "Powered by Hayula Video Studio", ensure_ascii=False)} }}
  ],
  audio: {{
    music: "",          // relative path in assets/, e.g. "assets/music.mp3"
    musicVolume: 0.25,
    voiceover: "",      // relative path in assets/, e.g. "assets/voice.mp3"
    sfx: []             // [{{ at: 1.2, file: "assets/whoosh.wav", volume: 0.8 }}]
  }}
}};
"""
    if template_id == "social-short-9x16":
        beats = (
            [
                {"badge": "01 · الفكرة", "headline": default_title, "body": default_sub},
                {"badge": "02 · التصميم", "headline": "موشن جرافيك و 3D بالكود", "body": "نصوص عربية RTL حادة وحركات سلسة 30/60 إطار في الثانية."},
                {"badge": "03 · المونتاج", "headline": "تقطيع ذكي + كابشن متزامن", "body": "قص الصمت تلقائياً وتلوين سينمائي ومكساج صوتي محلي بالكامل."},
            ]
            if is_ar
            else [
                {"badge": "01 · HOOK", "headline": default_title, "body": default_sub},
                {"badge": "02 · DESIGN", "headline": "Motion Graphics & 3D in Code", "body": "Crisp typography, smooth 30/60fps animations, zero watermarks."},
                {"badge": "03 · MONTAGE", "headline": "Auto-Cut + Synced Captions", "body": "Trim silence, color grade, and mix audio 100% locally."},
            ]
        )
        return f"""// Hayula Video Studio — Vertical Short (9:16) Settings
window.HAYULA_SETTINGS = {{
  lang: {json.dumps(lang)},
  dir: {json.dumps("rtl" if is_ar else "ltr")},
  width: {width},
  height: {height},
  fps: {fps},
  duration: {duration},
  brand: {json.dumps("هيولى · Hayula" if is_ar else "Hayula Studio", ensure_ascii=False)},
  bg: "#07090f",
  panel: "#111626",
  accent: "#64FFDA",
  accent2: "#00B4D8",
  text: "#F4F7FF",
  beats: {json.dumps(beats, ensure_ascii=False, indent=2)},
  cta: {json.dumps("جرّب استوديو هيولى الآن 🐉" if is_ar else "Build with Hayula Studio 🐉", ensure_ascii=False)},
  audio: {{
    music: "",
    musicVolume: 0.25,
    voiceover: "",
    sfx: []
  }}
}};
"""
    stats = (
        [
            {"label": "السرعة المحلية", "value": "100%", "note": "بدون سحابة إلزامية"},
            {"label": "الدقة القصوى", "value": "4K", "note": "16:9 · 9:16 · 1:1"},
            {"label": "المحركات", "value": "3+", "note": "HTML · 3D · FFmpeg"},
        ]
        if is_ar
        else [
            {"label": "Local First", "value": "100%", "note": "Zero forced cloud"},
            {"label": "Resolution", "value": "4K", "note": "16:9 · 9:16 · 1:1"},
            {"label": "Pipelines", "value": "3+", "note": "Motion · 3D · Montage"},
        ]
    )
    return f"""// Hayula Video Studio — Settings (edit any value and re-render)
window.HAYULA_SETTINGS = {{
  lang: {json.dumps(lang)},
  dir: {json.dumps("rtl" if is_ar else "ltr")},
  width: {width},
  height: {height},
  fps: {fps},
  duration: {duration},
  brand: {json.dumps("هيولى · HayulaLab" if is_ar else "HayulaLab", ensure_ascii=False)},
  kicker: {json.dumps("استوديو الفيديو بالذكاء الاصطناعي" if is_ar else "AI VIDEO DESIGN STUDIO", ensure_ascii=False)},
  title: {json.dumps(default_title, ensure_ascii=False)},
  subtitle: {json.dumps(default_sub, ensure_ascii=False)},
  cta: {json.dumps("أنشئ فيديوهاتك بالكود والمونتاج الذكي" if is_ar else "Design, Animate & Edit Videos Locally", ensure_ascii=False)},
  bg: "#080910",
  surface: "#121524",
  accent: "#64FFDA",
  accent2: "#00B4D8",
  text: "#F5F7FF",
  muted: "#94A3B8",
  stats: {json.dumps(stats, ensure_ascii=False, indent=2)},
  audio: {{
    music: "",          // relative path in assets/, e.g. "assets/music.mp3"
    musicVolume: 0.25,
    voiceover: "",      // relative path in assets/, e.g. "assets/voice.mp3"
    sfx: []             // [{{ at: 0.5, file: "assets/pop.wav", volume: 0.8 }}]
  }}
}};
"""


def _motion_promo_html(template_id: str, width: int, height: int, fps: int, duration: float) -> str:
    """Self-contained deterministic HTML5 + CSS + Canvas/SVG motion-graphics composition.

    Works 100% offline without external CDN dependencies, while also exposing HyperFrames
    `data-composition-id` / `data-duration` / `data-fps` attributes and `window.__hayulaSeek(t)`.
    """
    is_short = template_id == "social-short-9x16"
    is_hf = template_id == "hyperframes-starter"
    comp_id = "hayula-short" if is_short else ("hf-starter" if is_hf else "hayula-promo")
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width={width}, height={height}, initial-scale=1.0">
<title>Hayula Video Studio</title>
<script src="./settings.js"></script>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {width}px; height: {height}px; overflow: hidden;
    background: #080910; color: #F5F7FF;
    font-family: 'Cairo', 'Noto Sans Arabic', 'Segoe UI', system-ui, sans-serif;
  }}
  #stage {{
    position: relative; width: {width}px; height: {height}px; overflow: hidden;
    background: radial-gradient(circle at 20% 20%, rgba(100,255,218,0.14), transparent 55%),
                radial-gradient(circle at 80% 80%, rgba(0,180,216,0.16), transparent 50%),
                var(--bg, #080910);
  }}
  canvas#bgfx {{ position: absolute; inset: 0; width: 100%; height: 100%; }}
  .scene {{
    position: absolute; inset: 0; display: flex; flex-direction: column;
    justify-content: center; align-items: center; padding: {"8%" if is_short else "7% 9%"};
    text-align: center; opacity: 0; will-change: transform, opacity;
  }}
  .kicker {{
    display: inline-block; padding: 10px 24px; border-radius: 999px;
    border: 1px solid rgba(100,255,218,0.45); background: rgba(100,255,218,0.10);
    color: var(--accent, #64FFDA); font-size: {30 if is_short else 26}px; font-weight: 700;
    letter-spacing: 0.04em; margin-bottom: 28px;
  }}
  .headline {{
    font-size: {78 if is_short else 92}px; font-weight: 800; line-height: 1.15;
    max-width: 90%; background: linear-gradient(120deg, #ffffff 30%, var(--accent, #64FFDA) 100%);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    margin-bottom: 24px;
  }}
  .subtitle {{
    font-size: {36 if is_short else 34}px; color: var(--muted, #A8B3CF);
    max-width: 82%; line-height: 1.5; font-weight: 500;
  }}
  .cards {{
    display: grid; grid-template-columns: {"1fr" if is_short else "repeat(3, 1fr)"};
    gap: 28px; width: 100%; max-width: {920 if is_short else 1480}px; margin-top: 36px;
  }}
  .card {{
    background: rgba(18, 21, 36, 0.88); border: 1px solid rgba(100,255,218,0.22);
    border-radius: 24px; padding: {34 if is_short else 40}px; text-align: start;
    box-shadow: 0 24px 60px rgba(0,0,0,0.45);
  }}
  .card-val {{
    font-size: {64 if is_short else 74}px; font-weight: 800; color: var(--accent, #64FFDA);
    line-height: 1.1; margin-bottom: 10px;
  }}
  .card-lbl {{ font-size: 28px; font-weight: 700; color: #fff; margin-bottom: 8px; }}
  .card-note {{ font-size: 24px; color: #94A3B8; }}
  .brand-bar {{
    position: absolute; top: 40px; inset-inline: 54px; display: flex;
    justify-content: space-between; align-items: center; z-index: 20;
    font-size: 24px; font-weight: 700; color: rgba(245,247,255,0.85);
  }}
  .pill {{
    padding: 8px 18px; border-radius: 999px; background: rgba(18,21,36,0.85);
    border: 1px solid rgba(100,255,218,0.28); color: var(--accent, #64FFDA);
  }}
  .progress-wrap {{
    position: absolute; bottom: 0; left: 0; right: 0; height: 8px; background: rgba(255,255,255,0.08); z-index: 30;
  }}
  .progress-bar {{
    height: 100%; width: 0%; background: linear-gradient(90deg, var(--accent, #64FFDA), var(--accent2, #00B4D8));
  }}
  .cta-box {{
    margin-top: 34px; padding: 22px 46px; border-radius: 18px;
    background: linear-gradient(135deg, var(--accent, #64FFDA), var(--accent2, #00B4D8));
    color: #061018; font-size: {34 if is_short else 36}px; font-weight: 800;
    box-shadow: 0 20px 50px rgba(100,255,218,0.32);
  }}
</style>
</head>
<body>
<div id="stage" data-composition-id="{comp_id}" data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{duration}">
  <canvas id="bgfx" width="{width}" height="{height}"></canvas>
  <div class="brand-bar">
    <span id="brandText">🐉 Hayula Studio</span>
    <span id="timecode" class="pill">00:00</span>
  </div>

  <section id="scene1" class="scene" data-start="0" data-duration="{duration * 0.36:.2f}">
    <div id="s1Kicker" class="kicker"></div>
    <h1 id="s1Title" class="headline"></h1>
    <p id="s1Sub" class="subtitle"></p>
  </section>

  <section id="scene2" class="scene" data-start="{duration * 0.34:.2f}" data-duration="{duration * 0.38:.2f}">
    <div id="s2Kicker" class="kicker"></div>
    <div id="s2Cards" class="cards"></div>
  </section>

  <section id="scene3" class="scene" data-start="{duration * 0.70:.2f}" data-duration="{duration * 0.30:.2f}">
    <h2 id="s3Title" class="headline"></h2>
    <div id="s3Cta" class="cta-box"></div>
  </section>

  <div class="progress-wrap"><div id="progressBar" class="progress-bar"></div></div>
</div>

<script>
(function() {{
  const S = window.HAYULA_SETTINGS || {{}};
  const dur = Number(S.duration || {duration});
  const W = Number(S.width || {width});
  const H = Number(S.height || {height});
  document.documentElement.lang = S.lang || 'ar';
  document.documentElement.dir = S.dir || (S.lang === 'en' ? 'ltr' : 'rtl');
  const stage = document.getElementById('stage');
  stage.style.setProperty('--bg', S.bg || '#080910');
  stage.style.setProperty('--accent', S.accent || '#64FFDA');
  stage.style.setProperty('--accent2', S.accent2 || '#00B4D8');
  stage.style.setProperty('--muted', S.muted || '#94A3B8');

  document.getElementById('brandText').textContent = '🐉 ' + (S.brand || 'Hayula Studio');
  const beats = Array.isArray(S.beats) ? S.beats : null;
  document.getElementById('s1Kicker').textContent = beats ? beats[0].badge : (S.kicker || 'HAYULA VIDEO STUDIO');
  document.getElementById('s1Title').textContent = beats ? beats[0].headline : (S.title || 'Hayula Video Studio');
  document.getElementById('s1Sub').textContent = beats ? beats[0].body : (S.subtitle || '');

  document.getElementById('s2Kicker').textContent = beats
    ? beats[1].badge
    : (S.lang === 'en' ? 'KEY CAPABILITIES' : 'أبرز القدرات');
  const cardsEl = document.getElementById('s2Cards');
  const items = beats
    ? beats.map((b, idx) => ({{ value: '0' + (idx + 1), label: b.headline, note: b.body }}))
    : (S.stats || []);
  cardsEl.innerHTML = '';
  items.forEach(item => {{
    const d = document.createElement('div');
    d.className = 'card';
    d.innerHTML = '<div class="card-val"></div><div class="card-lbl"></div><div class="card-note"></div>';
    d.querySelector('.card-val').textContent = item.value || '';
    d.querySelector('.card-lbl').textContent = item.label || '';
    d.querySelector('.card-note').textContent = item.note || '';
    cardsEl.appendChild(d);
  }});

  document.getElementById('s3Title').textContent = S.title || (beats ? beats[0].headline : 'Hayula Video Studio');
  document.getElementById('s3Cta').textContent = S.cta || 'Hayula Video Studio';

  const canvas = document.getElementById('bgfx');
  const ctx = canvas.getContext('2d');
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  const easeOut = x => 1 - Math.pow(1 - clamp(x, 0, 1), 3);
  const envelope = (t, start, end, fade = 0.45) => {{
    if (t < start || t > end) return 0;
    const enter = easeOut((t - start) / fade);
    const exit = easeOut((end - t) / fade);
    return Math.min(enter, exit);
  }};

  function drawBg(t) {{
    ctx.clearRect(0, 0, W, H);
    // Subtle animated grid + orbital particles
    ctx.strokeStyle = 'rgba(100,255,218,0.06)';
    ctx.lineWidth = 1;
    const step = 80;
    const ox = (t * 26) % step;
    for (let x = -step; x < W + step; x += step) {{
      ctx.beginPath(); ctx.moveTo(x + ox, 0); ctx.lineTo(x + ox, H); ctx.stroke();
    }}
    for (let y = 0; y < H; y += step) {{
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke();
    }}
    for (let i = 0; i < 24; i++) {{
      const ang = t * (0.3 + (i % 5) * 0.08) + i * 1.7;
      const rx = W * (0.18 + (i % 7) * 0.11);
      const ry = H * (0.16 + ((i * 3) % 7) * 0.10);
      const px = W * 0.5 + Math.cos(ang) * rx;
      const py = H * 0.5 + Math.sin(ang * 0.85) * ry;
      const r = 3 + (i % 4) * 2.5;
      ctx.fillStyle = i % 2 === 0 ? 'rgba(100,255,218,0.34)' : 'rgba(0,180,216,0.28)';
      ctx.beginPath(); ctx.arc(px, py, r, 0, Math.PI * 2); ctx.fill();
    }}
  }}

  const s1 = document.getElementById('scene1');
  const s2 = document.getElementById('scene2');
  const s3 = document.getElementById('scene3');
  const pb = document.getElementById('progressBar');
  const tc = document.getElementById('timecode');

  function renderAt(t) {{
    t = clamp(Number(t) || 0, 0, dur);
    drawBg(t);
    pb.style.width = ((t / dur) * 100).toFixed(2) + '%';
    const secs = Math.floor(t);
    const ms = Math.floor((t - secs) * 10);
    tc.textContent = String(Math.floor(secs / 60)).padStart(2, '0') + ':' + String(secs % 60).padStart(2, '0') + '.' + ms;

    const a1 = envelope(t, 0, dur * 0.38, 0.5);
    s1.style.opacity = a1;
    s1.style.transform = `translateY(${{(1 - a1) * 32}}px) scale(${{0.96 + a1 * 0.04}})`;

    const a2 = envelope(t, dur * 0.34, dur * 0.74, 0.5);
    s2.style.opacity = a2;
    s2.style.transform = `translateY(${{(1 - a2) * 36}}px)`;
    const cardNodes = cardsEl.querySelectorAll('.card');
    cardNodes.forEach((c, idx) => {{
      const local = easeOut((t - (dur * 0.35 + idx * 0.22)) / 0.45);
      c.style.opacity = local * a2;
      c.style.transform = `translateY(${{(1 - local) * 42}}px)`;
    }});

    const a3 = envelope(t, dur * 0.69, dur + 0.5, 0.55);
    s3.style.opacity = a3;
    s3.style.transform = `scale(${{0.92 + a3 * 0.08}})`;
  }}

  // Deterministic seek API used by Hayula Renderer & HyperFrames
  window.__hayulaSeek = renderAt;
  window.__hayulaDuration = dur;
  window.__hf = {{ seek: renderAt, duration: dur }};
  renderAt(0);

  // Interactive browser preview loop (automatically paused when headless renderer seeks)
  if (!window.__HAYULA_HEADLESS__) {{
    let startTs = null;
    function tick(ts) {{
      if (window.__HAYULA_HEADLESS__) return;
      if (startTs === null) startTs = ts;
      const elapsed = ((ts - startTs) / 1000) % dur;
      renderAt(elapsed);
      requestAnimationFrame(tick);
    }}
    requestAnimationFrame(tick);
  }}
}})();
</script>
</body>
</html>
"""


def _cinema_3d_html(width: int, height: int, fps: int, duration: float) -> str:
    """Pure-code deterministic 3D cinema engine (software 3D projection on Canvas — zero CDN/GPU flakiness,
    supports Three.js upgrade seamlessly while guaranteeing deterministic headless renders everywhere)."""
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<title>Hayula 3D Code Cinema</title>
<script src="./settings.js"></script>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: {width}px; height: {height}px; overflow: hidden; background: #050712;
    font-family: 'Cairo', 'Noto Sans Arabic', 'Segoe UI', system-ui, sans-serif; }}
  #stage {{ position: relative; width: {width}px; height: {height}px; overflow: hidden; }}
  canvas {{ display: block; width: {width}px; height: {height}px; }}
  .letterbox-top, .letterbox-bottom {{
    position: absolute; left: 0; right: 0; height: 7.5%; background: #000; z-index: 10;
  }}
  .letterbox-top {{ top: 0; }} .letterbox-bottom {{ bottom: 0; }}
  .caption-bar {{
    position: absolute; bottom: 11%; left: 8%; right: 8%; text-align: center; z-index: 20;
    pointer-events: none;
  }}
  .caption-pill {{
    display: inline-block; padding: 14px 34px; border-radius: 16px;
    background: rgba(5, 8, 20, 0.78); border: 1px solid rgba(100,255,218,0.35);
    color: #F8FAFC; font-size: 40px; font-weight: 800; text-shadow: 0 2px 14px rgba(0,0,0,0.65);
    transition: none;
  }}
  .hud {{
    position: absolute; top: 9.5%; inset-inline: 4%; display: flex; justify-content: space-between;
    z-index: 20; font-size: 20px; color: rgba(100,255,218,0.75); font-family: ui-monospace, monospace;
  }}
</style>
</head>
<body>
<div id="stage" data-composition-id="hayula-3d-cinema" data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{duration}">
  <canvas id="scene3d" width="{width}" height="{height}"></canvas>
  <div class="letterbox-top"></div>
  <div class="letterbox-bottom"></div>
  <div class="hud"><span id="hudCam">CAM 35MM · DOLLY</span><span id="hudTc">00:00.0</span></div>
  <div class="caption-bar"><span id="captionPill" class="caption-pill"></span></div>
</div>
<script>
(function() {{
  const S = window.HAYULA_SETTINGS || {{}};
  const W = Number(S.width || {width});
  const H = Number(S.height || {height});
  const dur = Number(S.duration || {duration});
  document.documentElement.lang = S.lang || 'ar';
  document.documentElement.dir = S.dir || (S.lang === 'en' ? 'ltr' : 'rtl');

  const canvas = document.getElementById('scene3d');
  const ctx = canvas.getContext('2d');
  const captionEl = document.getElementById('captionPill');
  const hudCam = document.getElementById('hudCam');
  const hudTc = document.getElementById('hudTc');

  // Procedural 3D city/monolith + floating crystal hero (pure-code 3D mesh + lighting)
  function makeBox(cx, cy, cz, sx, sy, sz, hue) {{
    const hx = sx/2, hy = sy/2, hz = sz/2;
    const v = [
      [cx-hx, cy-hy, cz-hz], [cx+hx, cy-hy, cz-hz], [cx+hx, cy+hy, cz-hz], [cx-hx, cy+hy, cz-hz],
      [cx-hx, cy-hy, cz+hz], [cx+hx, cy-hy, cz+hz], [cx+hx, cy+hy, cz+hz], [cx-hx, cy+hy, cz+hz],
    ];
    const faces = [
      [0,1,2,3], [5,4,7,6], [4,0,3,7], [1,5,6,2], [3,2,6,7], [4,5,1,0]
    ];
    return {{ v, faces, hue }};
  }}

  const meshes = [];
  // Procedural futuristic monolith architecture
  for (let i = -3; i <= 3; i++) {{
    for (let j = -2; j <= 2; j++) {{
      if (i === 0 && j === 0) continue;
      const h = 1.2 + ((Math.abs(i * 7 + j * 13) % 5) * 0.65);
      meshes.push(makeBox(i * 2.2, h / 2 - 1.4, j * 2.4 - 2.0, 0.9, h, 0.9, (i + j) % 2 === 0 ? 168 : 196));
    }}
  }}
  // Floating hero octahedron/crystal at center
  const heroVerts = [[0,1.4,0],[1.0,0,0],[0,0,1.0],[-1.0,0,0],[0,0,-1.0],[0,-1.4,0]];
  const heroFaces = [[0,1,2],[0,2,3],[0,3,4],[0,4,1],[5,2,1],[5,3,2],[5,4,3],[5,1,4]];

  const stars = Array.from({{length: 110}}, (_, i) => ({{
    x: ((i * 197.3) % 1) * W,
    y: ((i * 73.1) % 0.65) * H,
    r: 1 + (i % 3) * 0.9,
    phase: i * 0.7
  }}));

  function rotY(p, a) {{
    const c = Math.cos(a), s = Math.sin(a);
    return [p[0]*c - p[2]*s, p[1], p[0]*s + p[2]*c];
  }}
  function rotX(p, a) {{
    const c = Math.cos(a), s = Math.sin(a);
    return [p[0], p[1]*c - p[2]*s, p[1]*s + p[2]*c];
  }}

  function renderAt(t) {{
    t = Math.max(0, Math.min(dur, Number(t) || 0));
    const speed = Number(S.cameraSpeed || 1.0);
    const camYaw = -0.55 + (t / dur) * 1.15 * speed;
    const camPitch = -0.18 + Math.sin(t * 0.5) * 0.06;
    const camDist = 9.5 - Math.sin((t / dur) * Math.PI) * 2.4;
    const fov = W * 0.68;

    // Sky gradient
    const sky = ctx.createLinearGradient(0, 0, 0, H);
    sky.addColorStop(0, S.skyTop || '#050712');
    sky.addColorStop(0.62, S.skyBottom || '#0e1b2c');
    sky.addColorStop(1, '#04060d');
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, W, H);

    // Stars & volumetric glow
    for (const st of stars) {{
      const tw = 0.35 + 0.65 * Math.abs(Math.sin(t * 1.6 + st.phase));
      ctx.fillStyle = `rgba(220,245,255,${{tw.toFixed(2)}})`;
      ctx.beginPath(); ctx.arc(st.x, st.y, st.r, 0, Math.PI * 2); ctx.fill();
    }}
    const glow = ctx.createRadialGradient(W*0.5, H*0.46, 20, W*0.5, H*0.46, W*0.42);
    glow.addColorStop(0, 'rgba(100,255,218,0.22)');
    glow.addColorStop(0.5, 'rgba(0,180,216,0.08)');
    glow.addColorStop(1, 'transparent');
    ctx.fillStyle = glow;
    ctx.fillRect(0, 0, W, H);

    const project = (pt) => {{
      let q = rotY(pt, camYaw);
      q = rotX(q, camPitch);
      const z = q[2] + camDist;
      if (z <= 0.3) return null;
      return [W * 0.5 + (q[0] * fov) / z, H * 0.52 - (q[1] * fov) / z, z];
    }};

    // Ground perspective grid
    ctx.strokeStyle = 'rgba(100,255,218,0.12)';
    ctx.lineWidth = 1.5;
    for (let g = -8; g <= 8; g++) {{
      const a = project([g * 1.4, -1.4, -9]);
      const b = project([g * 1.4, -1.4, 7]);
      if (a && b) {{ ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke(); }}
      const c = project([-11, -1.4, g * 1.2]);
      const d = project([11, -1.4, g * 1.2]);
      if (c && d) {{ ctx.beginPath(); ctx.moveTo(c[0], c[1]); ctx.lineTo(d[0], d[1]); ctx.stroke(); }}
    }}

    // Collect & painter-sort all 3D polygons
    const light = [0.45, 0.72, -0.52];
    const polys = [];
    const pushMesh = (verts, faces, hue, isHero) => {{
      const proj = verts.map(project);
      for (const f of faces) {{
        const pts = f.map(i => proj[i]);
        if (pts.some(p => !p)) continue;
        const avgZ = pts.reduce((s, p) => s + p[2], 0) / pts.length;
        const p0 = verts[f[0]], p1 = verts[f[1]], p2 = verts[f[2]];
        const ux = p1[0]-p0[0], uy = p1[1]-p0[1], uz = p1[2]-p0[2];
        const vx = p2[0]-p0[0], vy = p2[1]-p0[1], vz = p2[2]-p0[2];
        let nx = uy*vz - uz*vy, ny = uz*vx - ux*vz, nz = ux*vy - uy*vx;
        const nl = Math.hypot(nx, ny, nz) || 1;
        nx /= nl; ny /= nl; nz /= nl;
        const shade = Math.max(0.18, Math.min(1.0, nx*light[0] + ny*light[1] + nz*light[2] + 0.35));
        polys.push({{ pts, avgZ, shade, hue, isHero }});
      }}
    }};

    for (const m of meshes) pushMesh(m.v, m.faces, m.hue, false);
    const heroTransformed = heroVerts.map(v => {{
      let p = rotY(v, t * 1.25);
      p = rotX(p, Math.sin(t * 0.9) * 0.35);
      return [p[0], p[1] + 0.55 + Math.sin(t * 2.1) * 0.25, p[2] - 0.5];
    }});
    pushMesh(heroTransformed, heroFaces, 165, true);

    polys.sort((a, b) => b.avgZ - a.avgZ);
    for (const poly of polys) {{
      ctx.beginPath();
      ctx.moveTo(poly.pts[0][0], poly.pts[0][1]);
      for (let i = 1; i < poly.pts.length; i++) ctx.lineTo(poly.pts[i][0], poly.pts[i][1]);
      ctx.closePath();
      const lit = poly.isHero ? (32 + poly.shade * 44) : (10 + poly.shade * 26);
      const sat = poly.isHero ? 92 : 55;
      ctx.fillStyle = `hsla(${{poly.hue}}, ${{sat}}%, ${{lit.toFixed(1)}}%, ${{poly.isHero ? 0.92 : 0.86}})`;
      ctx.fill();
      ctx.strokeStyle = poly.isHero ? 'rgba(100,255,218,0.85)' : 'rgba(100,255,218,0.22)';
      ctx.lineWidth = poly.isHero ? 2.2 : 1;
      ctx.stroke();
    }}

    // Captions & HUD
    const caps = Array.isArray(S.captions) ? S.captions : [];
    const active = caps.find(c => t >= c.start && t <= c.end);
    if (active && active.text) {{
      captionEl.textContent = active.text;
      captionEl.style.opacity = '1';
    }} else {{
      captionEl.style.opacity = '0';
    }}
    hudCam.textContent = `CAM 35MM · YAW ${{(camYaw * 57.3).toFixed(0)}}° · DIST ${{camDist.toFixed(1)}}M`;
    hudTc.textContent = `00:${{String(Math.floor(t)).padStart(2,'0')}}.${{Math.floor((t%1)*10)}}`;
  }}

  window.__hayulaSeek = renderAt;
  window.__hayulaDuration = dur;
  window.__hf = {{ seek: renderAt, duration: dur }};
  renderAt(0);

  if (!window.__HAYULA_HEADLESS__) {{
    let startTs = null;
    function loop(ts) {{
      if (window.__HAYULA_HEADLESS__) return;
      if (startTs === null) startTs = ts;
      renderAt(((ts - startTs) / 1000) % dur);
      requestAnimationFrame(loop);
    }}
    requestAnimationFrame(loop);
  }}
}})();
</script>
</body>
</html>
"""


def _sync_audio_mjs() -> str:
    return """#!/usr/bin/env node
// Sync audio timing metadata from settings.js into index.html <audio> tags for HyperFrames.
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';

const dir = process.argv[2] ? path.resolve(process.argv[2]) : process.cwd();
const settingsPath = path.join(dir, 'settings.js');
const htmlPath = path.join(dir, 'index.html');
if (!fs.existsSync(settingsPath) || !fs.existsSync(htmlPath)) {
  console.error('Expected settings.js and index.html in', dir);
  process.exit(1);
}
const sandbox = { window: {} };
vm.runInNewContext(fs.readFileSync(settingsPath, 'utf8'), sandbox);
const audio = (sandbox.window.HAYULA_SETTINGS || {}).audio || {};
const tags = [];
if (audio.voiceover) {
  tags.push(`  <audio data-track="voiceover" data-start="0" src="${audio.voiceover}"></audio>`);
}
if (audio.music) {
  tags.push(`  <audio data-track="music" data-start="0" data-volume="${audio.musicVolume ?? 0.25}" src="${audio.music}"></audio>`);
}
for (const s of audio.sfx || []) {
  if (s && s.file) {
    tags.push(`  <audio data-track="sfx" data-start="${s.at ?? 0}" data-volume="${s.volume ?? 0.8}" src="${s.file}"></audio>`);
  }
}
const block = `<!-- HAYULA_AUDIO_START -->\\n${tags.join('\\n')}\\n<!-- HAYULA_AUDIO_END -->`;
let html = fs.readFileSync(htmlPath, 'utf8');
if (/<!-- HAYULA_AUDIO_START -->[\\s\\S]*?<!-- HAYULA_AUDIO_END -->/.test(html)) {
  html = html.replace(/<!-- HAYULA_AUDIO_START -->[\\s\\S]*?<!-- HAYULA_AUDIO_END -->/, block);
} else {
  html = html.replace('</body>', `${block}\\n</body>`);
}
fs.writeFileSync(htmlPath, html, 'utf8');
console.log(`Synced ${tags.length} audio track(s) into ${htmlPath}`);
"""


def _default_edit_plan(width: int, height: int, fps: int, lang: str) -> dict[str, Any]:
    return {
        "schema": "hayula-montage-v1",
        "width": width,
        "height": height,
        "fps": fps,
        "lang": lang,
        "color_grade": "cinematic",
        "transition": "fade",
        "transition_duration": 0.35,
        "clips": [
            {
                "source": "raw/clip1.mp4",
                "start": 0.0,
                "end": None,
                "speed": 1.0,
                "auto_cut_silence": False,
                "mute": False,
            }
        ],
        "captions_srt": "",
        "music": "",
        "music_volume": 0.22,
        "voiceover": "",
        "overlay_html": "",
    }


def list_templates() -> list[dict[str, Any]]:
    return list(TEMPLATES)


def init_project(
    workspace_root: Path,
    name: str,
    template_id: str = "motion-promo-ar",
    aspect: str = "16:9",
    lang: str | None = None,
    title: str = "",
    subtitle: str = "",
    duration: float | None = None,
    fps: int | None = None,
) -> dict[str, Any]:
    """Scaffold a new Hayula Video Studio project under `<workspace>/videos/<slug>`."""
    tpl = TEMPLATE_MAP.get(template_id)
    if tpl is None:
        raise ValueError(f"Unknown template {template_id!r}. Available: {', '.join(TEMPLATE_MAP)}")
    slug = _safe_project_slug(name)
    width, height = _parse_aspect(aspect or tpl["default_aspect"])
    chosen_lang = lang or tpl["default_lang"]
    chosen_dur = float(duration or tpl["duration"])
    chosen_fps = int(fps or tpl["fps"])

    videos_root = (workspace_root / "videos").resolve()
    project_dir = (videos_root / slug).resolve()
    if videos_root not in project_dir.parents:
        raise PermissionError("Invalid project path")
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "assets").mkdir(exist_ok=True)
    (project_dir / "renders").mkdir(exist_ok=True)

    settings_js = _default_settings_js(template_id, chosen_lang, width, height, chosen_fps, chosen_dur, title, subtitle)
    (project_dir / "settings.js").write_text(settings_js, encoding="utf-8")
    (project_dir / "sync-audio.mjs").write_text(_sync_audio_mjs(), encoding="utf-8")

    if template_id == "cinema-3d-scene":
        html = _cinema_3d_html(width, height, chosen_fps, chosen_dur)
    else:
        html = _motion_promo_html(template_id, width, height, chosen_fps, chosen_dur)
    (project_dir / "index.html").write_text(html, encoding="utf-8")

    if template_id == "montage-project":
        (project_dir / "raw").mkdir(exist_ok=True)
        (project_dir / "captions").mkdir(exist_ok=True)
        plan = _default_edit_plan(width, height, chosen_fps, chosen_lang)
        (project_dir / "edit_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

    meta = {
        "name": slug,
        "template": template_id,
        "category": tpl["category"],
        "aspect": aspect or tpl["default_aspect"],
        "width": width,
        "height": height,
        "fps": chosen_fps,
        "duration": chosen_dur,
        "lang": chosen_lang,
        "title": title,
        "created_at": time.time(),
    }
    (project_dir / "project.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    rel = project_dir.relative_to(workspace_root.resolve()).as_posix()
    return {"ok": True, "path": rel, "project": meta, "files": sorted(p.relative_to(project_dir).as_posix() for p in project_dir.rglob("*") if p.is_file())}


def discover_projects(workspace_root: Path) -> dict[str, Any]:
    """List video projects under `<workspace>/videos/` and standalone video files across the workspace."""
    root = workspace_root.resolve()
    projects: list[dict[str, Any]] = []
    videos_dir = root / "videos"
    if videos_dir.is_dir():
        for folder in sorted(videos_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not folder.is_dir() or folder.name.startswith("."):
                continue
            meta_file = folder / "project.json"
            meta: dict[str, Any] = {}
            if meta_file.is_file():
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                except Exception:
                    meta = {}
            renders = sorted(
                (p.relative_to(root).as_posix() for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in (".mp4", ".webm")),
                reverse=True,
            )
            stills = sorted(
                (p.relative_to(root).as_posix() for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg")),
                reverse=True,
            )
            projects.append({
                "name": meta.get("name") or folder.name,
                "path": folder.relative_to(root).as_posix(),
                "template": meta.get("template", "custom"),
                "category": meta.get("category", "motion-graphics"),
                "width": meta.get("width", 1920),
                "height": meta.get("height", 1080),
                "fps": meta.get("fps", 30),
                "duration": meta.get("duration", 10.0),
                "lang": meta.get("lang", "ar"),
                "has_html": (folder / "index.html").is_file(),
                "has_settings": (folder / "settings.js").is_file(),
                "has_edit_plan": (folder / "edit_plan.json").is_file(),
                "renders": renders[:20],
                "stills": stills[:20],
            })

    media_files: list[dict[str, Any]] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or any(part.startswith(".") or part == "node_modules" for part in p.relative_to(root).parts):
            continue
        if p.suffix.lower() in (".mp4", ".mov", ".mkv", ".webm"):
            st = p.stat()
            media_files.append({
                "path": p.relative_to(root).as_posix(),
                "name": p.name,
                "size": st.st_size,
                "modified": st.st_mtime,
            })
    media_files.sort(key=lambda m: m["modified"], reverse=True)
    return {"projects": projects[:100], "media": media_files[:100]}


# ---------------------------------------------------------------------------
# Settings & HTML Helpers
# ---------------------------------------------------------------------------


def _resolve_html_and_meta(target: Path) -> tuple[Path, dict[str, Any]]:
    if target.is_dir():
        html = target / "index.html"
        meta_path = target / "project.json"
    else:
        html = target
        meta_path = target.parent / "project.json"
    if not html.is_file():
        raise FileNotFoundError(f"HTML entry file not found: {html}")
    meta: dict[str, Any] = {}
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            meta = {}
    # Also parse data-width/height/fps/duration from HTML if present
    text = html.read_text(encoding="utf-8", errors="ignore")
    for key, attr, cast in (("width", "data-width", int), ("height", "data-height", int), ("fps", "data-fps", int), ("duration", "data-duration", float)):
        if key not in meta:
            m = re.search(rf'{attr}\s*=\s*"([^"]+)"', text)
            if m:
                try:
                    meta[key] = cast(m.group(1))
                except ValueError:
                    pass
    return html, meta


def _parse_audio_from_settings(project_dir: Path) -> dict[str, Any]:
    """Extract audio config from settings.js if present (best-effort without executing untrusted code)."""
    settings_file = project_dir / "settings.js"
    if not settings_file.is_file():
        return {}
    text = settings_file.read_text(encoding="utf-8", errors="ignore")
    out: dict[str, Any] = {"music": "", "musicVolume": 0.25, "voiceover": "", "sfx": []}
    m_music = re.search(r'music\s*:\s*"([^"]*)"', text)
    if m_music:
        out["music"] = m_music.group(1)
    m_vol = re.search(r'musicVolume\s*:\s*([0-9.]+)', text)
    if m_vol:
        out["musicVolume"] = float(m_vol.group(1))
    m_vo = re.search(r'voiceover\s*:\s*"([^"]*)"', text)
    if m_vo:
        out["voiceover"] = m_vo.group(1)
    return out


# ---------------------------------------------------------------------------
# Deterministic Frame Renderer (Playwright + FFmpeg & HyperFrames CLI)
# ---------------------------------------------------------------------------


def _launch_chromium(pw):
    """Launch headless Chromium via Playwright, falling back to system google-chrome/chromium."""
    launch_args = [
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--use-gl=angle",
        "--use-angle=swiftshader-webgl",
        "--enable-webgl",
        "--ignore-gpu-blocklist",
    ]
    try:
        return pw.chromium.launch(headless=True, args=launch_args)
    except Exception:
        chrome = _which_cmd(["google-chrome", "chromium", "chromium-browser"])
        if not chrome:
            raise
        return pw.chromium.launch(headless=True, executable_path=chrome, args=launch_args)


def _seek_page_js() -> str:
    return """(t) => {
      window.__HAYULA_HEADLESS__ = true;
      if (typeof window.__hayulaSeek === 'function') {
        window.__hayulaSeek(t);
      } else if (window.__hf && typeof window.__hf.seek === 'function') {
        window.__hf.seek(t);
      } else if (window.gsap && window.gsap.globalTimeline) {
        window.gsap.globalTimeline.pause().time(t, false);
      }
      if (document.getAnimations) {
        for (const anim of document.getAnimations()) {
          try { anim.pause(); anim.currentTime = t * 1000; } catch (e) {}
        }
      }
    }"""


def render_look_test(
    target: Path,
    output_png: Path,
    time_s: float = 1.5,
    width: int | None = None,
    height: int | None = None,
) -> dict[str, Any]:
    """Render a single deterministic look-test keyframe PNG for visual approval before full render."""
    from playwright.sync_api import sync_playwright

    html, meta = _resolve_html_and_meta(target)
    w = int(width or meta.get("width", 1920))
    h = int(height or meta.get("height", 1080))
    output_png.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        browser = _launch_chromium(pw)
        try:
            page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
            page.add_init_script("window.__HAYULA_HEADLESS__ = true;")
            page.goto(html.resolve().as_uri(), wait_until="load", timeout=30000)
            page.evaluate(_seek_page_js(), float(time_s))
            page.wait_for_timeout(40)
            page.screenshot(path=str(output_png), type="png")
        finally:
            browser.close()

    return {"ok": True, "output": str(output_png), "width": w, "height": h, "time_s": float(time_s)}


def _mix_audio_into_video(video_in: Path, video_out: Path, project_dir: Path, audio_cfg: dict[str, Any], duration: float) -> Path:
    ffmpeg = _which_cmd(["ffmpeg"])
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required for audio mixing.")

    inputs: list[str] = ["-i", str(video_in)]
    filter_parts: list[str] = []
    mix_labels: list[str] = []
    idx = 1

    vo = (audio_cfg.get("voiceover") or "").strip()
    music = (audio_cfg.get("music") or "").strip()

    vo_path = (project_dir / vo).resolve() if vo else None
    music_path = (project_dir / music).resolve() if music else None
    has_vo = bool(vo_path and vo_path.is_file() and project_dir.resolve() in vo_path.parents)
    has_music = bool(music_path and music_path.is_file() and project_dir.resolve() in music_path.parents)

    if not has_vo and not has_music:
        if video_in != video_out:
            shutil.copy2(video_in, video_out)
        return video_out

    if has_vo:
        inputs += ["-i", str(vo_path)]
        filter_parts.append(f"[{idx}:a]aresample=48000,volume=1.0[vo]")
        mix_labels.append("[vo]")
        idx += 1

    if has_music:
        inputs += ["-stream_loop", "-1", "-i", str(music_path)]
        vol = float(audio_cfg.get("musicVolume", 0.25))
        fade_out = max(0.0, duration - 1.0)
        filter_parts.append(
            f"[{idx}:a]aresample=48000,atrim=0:{duration:.3f},volume={vol:.3f},"
            f"afade=t=in:st=0:d=0.5,afade=t=out:st={fade_out:.3f}:d=1.0[bgm]"
        )
        mix_labels.append("[bgm]")
        idx += 1

    if len(mix_labels) == 2:
        filter_parts.append("[vo][bgm]amix=inputs=2:duration=longest:dropout_transition=2,alimiter=limit=0.95[aout]")
    else:
        filter_parts.append(f"{mix_labels[0]}acopy[aout]")

    cmd = [
        ffmpeg, "-y",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", "0:v:0",
        "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        str(video_out),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg audio mix failed: {res.stderr[-600:]}")
    return video_out


def render_html_video(
    target: Path,
    output_mp4: Path,
    *,
    engine: str = "auto",
    width: int | None = None,
    height: int | None = None,
    fps: int | None = None,
    duration: float | None = None,
    crf: int = 18,
    progress_cb: Callable[[float, str], None] | None = None,
) -> dict[str, Any]:
    """Render an HTML/CSS/GSAP/Canvas/3D project to deterministic H.264 MP4.

    - `engine="hyperframes"`: delegates to `hyperframes` / `npx --yes hyperframes render`
    - `engine="playwright"`: uses built-in headless Chromium frame-stepping piped directly to FFmpeg
    - `engine="auto"`: uses Playwright+FFmpeg locally (fast, offline) unless `hyperframes` binary is explicitly installed
      and project template is `hyperframes-starter`.
    """
    html, meta = _resolve_html_and_meta(target)
    project_dir = html.parent
    w = int(width or meta.get("width", 1920))
    h = int(height or meta.get("height", 1080))
    chosen_fps = int(fps or meta.get("fps", 30))
    chosen_dur = float(duration or meta.get("duration", 10.0))
    if chosen_dur <= 0 or chosen_fps <= 0:
        raise ValueError("duration and fps must be positive.")

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()

    use_hf = engine == "hyperframes" or (
        engine == "auto" and meta.get("template") == "hyperframes-starter" and bool(_which_cmd(["hyperframes"]))
    )

    if use_hf:
        hf_bin = _which_cmd(["hyperframes"])
        npx_bin = _which_cmd(["npx"])
        if not hf_bin and not npx_bin:
            raise RuntimeError("HyperFrames requires `hyperframes` or `npx` (Node.js) on PATH.")
        if progress_cb:
            progress_cb(0.1, "Running HyperFrames render...")
        cmd = (
            [hf_bin, "render", str(project_dir), "-o", str(output_mp4)]
            if hf_bin
            else [npx_bin, "--yes", "hyperframes", "render", str(project_dir), "-o", str(output_mp4)]
        )
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"HyperFrames render failed: {(res.stderr or res.stdout)[-800:]}")
        if progress_cb:
            progress_cb(1.0, "Completed HyperFrames render")
        return {
            "ok": True,
            "engine": "hyperframes",
            "output": str(output_mp4),
            "width": w,
            "height": h,
            "fps": chosen_fps,
            "duration": chosen_dur,
            "elapsed_s": round(time.monotonic() - started, 2),
        }

    # Built-in deterministic Playwright + FFmpeg pipeline
    ffmpeg = _which_cmd(["ffmpeg"])
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not installed. Run `hayula video doctor` for setup instructions.")

    from playwright.sync_api import sync_playwright

    total_frames = max(1, int(round(chosen_dur * chosen_fps)))
    audio_cfg = _parse_audio_from_settings(project_dir)
    needs_audio_mix = bool(audio_cfg.get("voiceover") or audio_cfg.get("music"))

    with tempfile.TemporaryDirectory(prefix="hayula-render-") as tmpdir:
        raw_mp4 = Path(tmpdir) / "video_only.mp4" if needs_audio_mix else output_mp4
        ff_cmd = [
            ffmpeg, "-y",
            "-f", "image2pipe",
            "-vcodec", "png",
            "-framerate", str(chosen_fps),
            "-i", "-",
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", str(crf),
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(raw_mp4),
        ]
        ff_proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        assert ff_proc.stdin is not None and ff_proc.stderr is not None
        try:
            with sync_playwright() as pw:
                browser = _launch_chromium(pw)
                try:
                    page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
                    page.add_init_script("window.__HAYULA_HEADLESS__ = true;")
                    page.goto(html.resolve().as_uri(), wait_until="load", timeout=30000)
                    # Check if page exposes a custom duration from settings.js
                    if duration is None:
                        page_dur = page.evaluate("() => Number(window.__hayulaDuration || (window.HAYULA_SETTINGS && window.HAYULA_SETTINGS.duration) || 0)")
                        if page_dur and page_dur > 0:
                            chosen_dur = float(page_dur)
                            total_frames = max(1, int(round(chosen_dur * chosen_fps)))
                    seek_fn = _seek_page_js()
                    for idx in range(total_frames):
                        t = idx / chosen_fps
                        page.evaluate(seek_fn, t)
                        png_bytes = page.screenshot(type="png")
                        ff_proc.stdin.write(png_bytes)
                        if progress_cb and (idx % max(1, chosen_fps // 2) == 0 or idx == total_frames - 1):
                            progress_cb((idx + 1) / total_frames, f"Rendering frame {idx + 1}/{total_frames}")
                finally:
                    browser.close()
        finally:
            try:
                ff_proc.stdin.close()
            except Exception:
                pass
        stderr_bytes = ff_proc.stderr.read()
        ff_proc.stderr.close()
        ff_proc.wait(timeout=300)
        if ff_proc.returncode != 0:
            raise RuntimeError(f"FFmpeg encode failed: {stderr_bytes.decode('utf-8', errors='replace')[-700:]}")

        if needs_audio_mix:
            if progress_cb:
                progress_cb(0.96, "Mixing audio tracks...")
            _mix_audio_into_video(raw_mp4, output_mp4, project_dir, audio_cfg, chosen_dur)

    if progress_cb:
        progress_cb(1.0, "Render complete")
    return {
        "ok": True,
        "engine": "playwright+ffmpeg",
        "output": str(output_mp4),
        "width": w,
        "height": h,
        "fps": chosen_fps,
        "frames": total_frames,
        "duration": round(total_frames / chosen_fps, 3),
        "elapsed_s": round(time.monotonic() - started, 2),
    }


# ---------------------------------------------------------------------------
# Montage & Raw-Footage Engine (FFmpeg / FFprobe)
# ---------------------------------------------------------------------------


def probe_media(media_path: Path) -> dict[str, Any]:
    """Return structured ffprobe metadata for a video or audio file."""
    ffprobe = _which_cmd(["ffprobe"])
    if not ffprobe:
        raise RuntimeError("ffprobe is not installed.")
    if not media_path.is_file():
        raise FileNotFoundError(f"Media file not found: {media_path}")
    cmd = [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(media_path)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {res.stderr[-400:]}")
    raw = json.loads(res.stdout or "{}")
    fmt = raw.get("format") or {}
    streams = raw.get("streams") or []
    vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
    astream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    fps_val = 0.0
    if vstream and vstream.get("avg_frame_rate") and "/" in str(vstream["avg_frame_rate"]):
        num, den = str(vstream["avg_frame_rate"]).split("/", 1)
        if float(den) > 0:
            fps_val = round(float(num) / float(den), 3)

    return {
        "path": str(media_path),
        "duration": round(float(fmt.get("duration") or 0.0), 3),
        "size_bytes": int(fmt.get("size") or media_path.stat().st_size),
        "format": fmt.get("format_name", ""),
        "has_video": vstream is not None,
        "has_audio": astream is not None,
        "width": int(vstream["width"]) if vstream and vstream.get("width") else None,
        "height": int(vstream["height"]) if vstream and vstream.get("height") else None,
        "fps": fps_val,
        "video_codec": vstream.get("codec_name") if vstream else None,
        "pix_fmt": vstream.get("pix_fmt") if vstream else None,
        "audio_codec": astream.get("codec_name") if astream else None,
        "sample_rate": int(astream["sample_rate"]) if astream and astream.get("sample_rate") else None,
    }


def detect_silences(
    input_path: Path,
    noise_db: float = -32.0,
    min_silence_s: float = 0.45,
    pad_s: float = 0.10,
) -> dict[str, Any]:
    """Detect silent spans via FFmpeg silencedetect and compute clean non-silent keep segments."""
    ffmpeg = _which_cmd(["ffmpeg"])
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not installed.")
    info = probe_media(input_path)
    duration = float(info["duration"])
    if not info["has_audio"]:
        return {"duration": duration, "silences": [], "keep_segments": [[0.0, duration]] if duration > 0 else []}

    cmd = [
        ffmpeg, "-i", str(input_path),
        "-af", f"silencedetect=noise={noise_db}dB:d={min_silence_s}",
        "-f", "null", "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    log = res.stderr or ""
    silences: list[tuple[float, float]] = []
    cur_start: float | None = None
    for line in log.splitlines():
        m_start = re.search(r"silence_start:\s*([0-9.]+)", line)
        if m_start:
            cur_start = float(m_start.group(1))
            continue
        m_end = re.search(r"silence_end:\s*([0-9.]+)", line)
        if m_end and cur_start is not None:
            silences.append((cur_start, float(m_end.group(1))))
            cur_start = None
    if cur_start is not None and duration > cur_start:
        silences.append((cur_start, duration))

    # Invert silences into keep segments with padding
    keep: list[list[float]] = []
    cursor = 0.0
    for s_start, s_end in silences:
        seg_end = min(duration, s_start + pad_s)
        if seg_end - cursor > 0.08:
            keep.append([round(cursor, 3), round(seg_end, 3)])
        cursor = max(cursor, s_end - pad_s)
    if duration - cursor > 0.08:
        keep.append([round(cursor, 3), round(duration, 3)])

    # Merge overlapping keep segments
    merged: list[list[float]] = []
    for seg in keep:
        if merged and seg[0] <= merged[-1][1] + 0.04:
            merged[-1][1] = max(merged[-1][1], seg[1])
        else:
            merged.append(seg)

    if not merged and duration > 0:
        merged = [[0.0, duration]]

    kept_total = round(sum(b - a for a, b in merged), 3)
    return {
        "duration": duration,
        "silences": [[round(a, 3), round(b, 3)] for a, b in silences],
        "keep_segments": merged,
        "kept_duration": kept_total,
        "removed_duration": round(max(0.0, duration - kept_total), 3),
    }


def auto_cut_silence(
    input_path: Path,
    output_path: Path,
    *,
    noise_db: float = -32.0,
    min_silence_s: float = 0.45,
    pad_s: float = 0.10,
) -> dict[str, Any]:
    """Automatically remove silent dead air from raw video footage and stitch clean jump-cuts."""
    ffmpeg = _which_cmd(["ffmpeg"])
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not installed.")
    info = probe_media(input_path)
    analysis = detect_silences(input_path, noise_db=noise_db, min_silence_s=min_silence_s, pad_s=pad_s)
    segs = analysis["keep_segments"]
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if len(segs) == 1 and abs(segs[0][0]) < 0.05 and abs(segs[0][1] - info["duration"]) < 0.05:
        shutil.copy2(input_path, output_path)
        return {"ok": True, "output": str(output_path), **analysis, "changed": False}

    v_parts, a_parts, concat_inputs = [], [], []
    for i, (s, e) in enumerate(segs):
        v_parts.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS[v{i}]")
        if info["has_audio"]:
            a_parts.append(f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS[a{i}]")
            concat_inputs.append(f"[v{i}][a{i}]")
        else:
            concat_inputs.append(f"[v{i}]")

    if info["has_audio"]:
        fc = ";".join(v_parts + a_parts) + f";{''.join(concat_inputs)}concat=n={len(segs)}:v=1:a=1[vout][aout]"
        maps = ["-map", "[vout]", "-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
    else:
        fc = ";".join(v_parts) + f";{''.join(concat_inputs)}concat=n={len(segs)}:v=1:a=0[vout]"
        maps = ["-map", "[vout]"]

    cmd = [
        ffmpeg, "-y", "-i", str(input_path),
        "-filter_complex", fc,
        *maps,
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(output_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg silence-cut failed: {res.stderr[-600:]}")
    return {"ok": True, "output": str(output_path), **analysis, "changed": True}


def extract_filmstrip(
    input_path: Path,
    output_png: Path,
    *,
    cols: int = 4,
    rows: int = 3,
    tile_width: int = 420,
) -> dict[str, Any]:
    """Generate a tiled visual contact sheet (filmstrip) from a video for fast AI/human QA review."""
    ffmpeg = _which_cmd(["ffmpeg"])
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not installed.")
    info = probe_media(input_path)
    duration = max(0.1, float(info["duration"]))
    count = max(1, cols * rows)
    sample_fps = count / duration
    output_png.parent.mkdir(parents=True, exist_ok=True)
    vf = f"fps={sample_fps:.6f},scale={tile_width}:-1,tile={cols}x{rows}:padding=6:margin=6:color=0x0a0a0f"
    cmd = [ffmpeg, "-y", "-i", str(input_path), "-vf", vf, "-frames:v", "1", str(output_png)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not output_png.is_file():
        raise RuntimeError(f"Filmstrip generation failed: {res.stderr[-500:]}")
    return {"ok": True, "output": str(output_png), "duration": duration, "grid": f"{cols}x{rows}"}


def montage_assemble(
    plan_path: Path,
    output_mp4: Path,
    *,
    progress_cb: Callable[[float, str], None] | None = None,
) -> dict[str, Any]:
    """Execute a declarative `edit_plan.json` montage: cuts, speed, color grade, captions, music & overlays."""
    ffmpeg = _which_cmd(["ffmpeg"])
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not installed.")
    if not plan_path.is_file():
        raise FileNotFoundError(f"Edit plan not found: {plan_path}")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    base_dir = plan_path.parent.resolve()
    width = int(plan.get("width", 1920))
    height = int(plan.get("height", 1080))
    fps = int(plan.get("fps", 30))
    grade_name = str(plan.get("color_grade") or "none").lower()
    grade_vf = COLOR_GRADE_FILTERS.get(grade_name, "")
    clips = plan.get("clips") or []
    if not clips:
        raise ValueError("edit_plan.json has no clips.")

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()

    with tempfile.TemporaryDirectory(prefix="hayula-montage-") as tmpdir:
        tmp = Path(tmpdir)
        prepared: list[Path] = []
        for idx, clip in enumerate(clips):
            src = (base_dir / str(clip["source"])).resolve()
            if not src.is_file():
                raise FileNotFoundError(f"Clip #{idx + 1} source not found: {src}")
            if progress_cb:
                progress_cb((idx / max(1, len(clips))) * 0.65, f"Processing clip {idx + 1}/{len(clips)}: {src.name}")

            work_src = src
            if clip.get("auto_cut_silence"):
                cut_tmp = tmp / f"cut_{idx}.mp4"
                auto_cut_silence(work_src, cut_tmp)
                work_src = cut_tmp

            info = probe_media(work_src)
            start_s = float(clip.get("start") or 0.0)
            end_s = clip.get("end")
            speed = float(clip.get("speed") or 1.0)
            mute = bool(clip.get("mute", False))

            vf_chain = [
                f"scale={width}:{height}:force_original_aspect_ratio=decrease",
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black",
                f"fps={fps}",
                "format=yuv420p",
            ]
            if abs(speed - 1.0) > 0.01:
                vf_chain.append(f"setpts=PTS/{speed:.4f}")
            if grade_vf:
                vf_chain.append(grade_vf)

            norm_out = tmp / f"norm_{idx:03d}.mp4"
            cmd = [ffmpeg, "-y"]
            if start_s > 0:
                cmd += ["-ss", f"{start_s:.3f}"]
            cmd += ["-i", str(work_src)]
            if end_s is not None:
                seg_dur = max(0.05, float(end_s) - start_s)
                cmd += ["-t", f"{seg_dur:.3f}"]

            if info["has_audio"] and not mute:
                af = f"aresample=48000,atempo={min(2.0, max(0.5, speed)):.3f}" if abs(speed - 1.0) > 0.01 else "aresample=48000"
                cmd += ["-vf", ",".join(vf_chain), "-af", af, "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k"]
            else:
                # Generate silent stereo track so concat stays clean across mixed clips
                cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
                        "-vf", ",".join(vf_chain), "-map", "0:v:0", "-map", "1:a:0", "-shortest",
                        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k"]

            cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "18", str(norm_out)]
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode != 0:
                raise RuntimeError(f"Clip #{idx + 1} normalize failed: {res.stderr[-600:]}")
            prepared.append(norm_out)

        if progress_cb:
            progress_cb(0.75, "Concatenating timeline...")

        concat_file = tmp / "concat.txt"
        concat_file.write_text("\n".join(f"file '{p.as_posix()}'" for p in prepared), encoding="utf-8")
        stitched = tmp / "stitched.mp4"
        res = subprocess.run(
            [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
             "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(stitched)],
            capture_output=True, text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"Concat failed: {res.stderr[-600:]}")

        current = stitched
        captions_srt = str(plan.get("captions_srt") or "").strip()
        if captions_srt:
            srt_path = (base_dir / captions_srt).resolve()
            if srt_path.is_file():
                if progress_cb:
                    progress_cb(0.85, "Burning captions...")
                captioned = tmp / "captioned.mp4"
                escaped = str(srt_path).replace("\\", "/").replace(":", "\\:")
                sub_vf = f"subtitles='{escaped}':force_style='FontName=Cairo,FontSize=24,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,Alignment=2,MarginV=42'"
                res = subprocess.run(
                    [ffmpeg, "-y", "-i", str(current), "-vf", sub_vf, "-c:a", "copy",
                     "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", str(captioned)],
                    capture_output=True, text=True,
                )
                if res.returncode == 0 and captioned.is_file():
                    current = captioned

        # Mix optional background music / voiceover
        stitched_info = probe_media(current)
        music = str(plan.get("music") or "").strip()
        voiceover = str(plan.get("voiceover") or "").strip()
        if music or voiceover:
            if progress_cb:
                progress_cb(0.92, "Mixing music & voiceover...")
            _mix_audio_into_video(
                current,
                output_mp4,
                base_dir,
                {"music": music, "musicVolume": float(plan.get("music_volume", 0.22)), "voiceover": voiceover},
                float(stitched_info["duration"] or 10.0),
            )
        else:
            shutil.copy2(current, output_mp4)

    if progress_cb:
        progress_cb(1.0, "Montage complete")
    final_info = probe_media(output_mp4)
    return {
        "ok": True,
        "output": str(output_mp4),
        "clips_count": len(prepared),
        "color_grade": grade_name,
        "duration": final_info["duration"],
        "width": final_info["width"],
        "height": final_info["height"],
        "elapsed_s": round(time.monotonic() - started, 2),
    }


# ---------------------------------------------------------------------------
# Visual QA Verification
# ---------------------------------------------------------------------------


def verify_video(
    video_path: Path,
    *,
    expected_width: int | None = None,
    expected_height: int | None = None,
    min_duration: float = 0.5,
    contact_sheet_out: Path | None = None,
) -> dict[str, Any]:
    """Verify rendered MP4 playability, dimensions, codec compatibility, and real frame motion."""
    issues: list[str] = []
    info = probe_media(video_path)
    if not info["has_video"]:
        issues.append("No video stream found.")
    if info["duration"] < min_duration:
        issues.append(f"Duration {info['duration']}s is below minimum {min_duration}s.")
    if expected_width and info["width"] != expected_width:
        issues.append(f"Width {info['width']} != expected {expected_width}.")
    if expected_height and info["height"] != expected_height:
        issues.append(f"Height {info['height']} != expected {expected_height}.")
    if info.get("pix_fmt") and info["pix_fmt"] not in ("yuv420p", "yuvj420p"):
        issues.append(f"Pixel format {info['pix_fmt']} may not play in Safari/QuickTime; use yuv420p.")

    # Motion check: sample 4 frames and measure average pixel difference
    motion_score = None
    ffmpeg = _which_cmd(["ffmpeg"])
    if ffmpeg and info["has_video"] and info["duration"] >= 0.4:
        with tempfile.TemporaryDirectory(prefix="hayula-qa-") as tmpdir:
            dur = float(info["duration"])
            times = [dur * p for p in (0.12, 0.38, 0.65, 0.88)]
            samples: list[bytes] = []
            for idx, ts in enumerate(times):
                frame_p = Path(tmpdir) / f"f{idx}.rgb"
                subprocess.run(
                    [ffmpeg, "-y", "-ss", f"{ts:.3f}", "-i", str(video_path), "-frames:v", "1",
                     "-vf", "scale=160:90", "-f", "rawvideo", "-pix_fmt", "rgb24", str(frame_p)],
                    capture_output=True,
                )
                if frame_p.is_file():
                    samples.append(frame_p.read_bytes())
            if len(samples) >= 2:
                diffs = []
                for a, b in zip(samples, samples[1:], strict=False):
                    n = min(len(a), len(b))
                    if n > 0:
                        diffs.append(sum(abs(x - y) for x, y in zip(a[:n], b[:n], strict=True)) / n)
                motion_score = round(sum(diffs) / len(diffs), 2) if diffs else 0.0
                if motion_score < 0.5:
                    issues.append(f"Video appears frozen or blank (mean frame delta={motion_score}).")

    sheet_path = None
    if contact_sheet_out and info["has_video"]:
        try:
            extract_filmstrip(video_path, contact_sheet_out, cols=3, rows=2, tile_width=360)
            sheet_path = str(contact_sheet_out)
        except Exception as e:
            issues.append(f"Contact sheet generation failed: {e}")

    return {
        "valid": len(issues) == 0,
        "issues": issues,
        "motion_score": motion_score,
        "contact_sheet": sheet_path,
        "media": info,
    }


# ---------------------------------------------------------------------------
# Optional AI Media Hooks (TTS Voiceover — Local First, Cloud Optional)
# ---------------------------------------------------------------------------


def generate_voiceover(
    text: str,
    output_audio: Path,
    *,
    lang: str = "ar",
    voice: str = "",
    provider: str = "auto",
) -> dict[str, Any]:
    """Generate voiceover audio using local edge-tts / piper or optional ElevenLabs/OpenAI keys."""
    output_audio.parent.mkdir(parents=True, exist_ok=True)
    clean_text = text.strip()
    if not clean_text:
        raise ValueError("Voiceover text is empty.")

    # 1. Local/Free edge-tts (best Arabic & English neural voices with zero API key)
    edge_bin = _which_cmd(["edge-tts"])
    if provider in ("auto", "edge-tts") and edge_bin:
        chosen_voice = voice or ("ar-SA-HamedNeural" if lang == "ar" else "en-US-AndrewNeural")
        res = subprocess.run(
            [edge_bin, "--voice", chosen_voice, "--text", clean_text, "--write-media", str(output_audio)],
            capture_output=True, text=True, timeout=60,
        )
        if res.returncode == 0 and output_audio.is_file():
            return {"ok": True, "provider": "edge-tts", "voice": chosen_voice, "output": str(output_audio)}

    # 2. Optional ElevenLabs API if ELEVENLABS_API_KEY is set
    el_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if provider in ("auto", "elevenlabs") and el_key:
        import requests

        vid = voice or "pNInz6obpgDQGcFmaJgB"  # multilingual v2 default
        r = requests.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{vid}",
            headers={"xi-api-key": el_key, "Content-Type": "application/json"},
            json={"text": clean_text, "model_id": "eleven_multilingual_v2"},
            timeout=60,
        )
        r.raise_for_status()
        output_audio.write_bytes(r.content)
        return {"ok": True, "provider": "elevenlabs", "voice": vid, "output": str(output_audio)}

    # 3. Optional OpenAI TTS if OPENAI_API_KEY is set
    oa_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if provider in ("auto", "openai") and oa_key:
        import requests

        chosen_voice = voice or "alloy"
        r = requests.post(
            "https://api.openai.com/v1/audio/speech",
            headers={"Authorization": f"Bearer {oa_key}", "Content-Type": "application/json"},
            json={"model": "gpt-4o-mini-tts", "voice": chosen_voice, "input": clean_text},
            timeout=60,
        )
        r.raise_for_status()
        output_audio.write_bytes(r.content)
        return {"ok": True, "provider": "openai", "voice": chosen_voice, "output": str(output_audio)}

    raise RuntimeError(
        "No TTS engine available. Install `pip install edge-tts` (free Arabic/English neural voices) "
        "or set ELEVENLABS_API_KEY / OPENAI_API_KEY."
    )


def format_duration_srt(seconds: float) -> str:
    ms = int(round((seconds - math.floor(seconds)) * 1000))
    total = int(math.floor(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(cues: list[dict[str, Any]], output_srt: Path) -> Path:
    """Write an SRT subtitle file from `[{start, end, text}]` cues (UTF-8, Arabic RTL safe)."""
    output_srt.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for idx, cue in enumerate(cues, start=1):
        lines.append(str(idx))
        lines.append(f"{format_duration_srt(float(cue['start']))} --> {format_duration_srt(float(cue['end']))}")
        lines.append(str(cue["text"]).strip())
        lines.append("")
    output_srt.write_text("\n".join(lines), encoding="utf-8")
    return output_srt


@dataclass
class RenderJob:
    job_id: str
    kind: str
    target: str
    status: str = "running"  # running | completed | error
    progress: float = 0.0
    message: str = ""
    result: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "kind": self.kind,
            "target": self.target,
            "status": self.status,
            "progress": round(self.progress, 3),
            "message": self.message,
            "result": self.result,
            "error": self.error,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }
