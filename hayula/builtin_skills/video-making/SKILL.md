---
name: video-making
description: Design and render motion graphics, promos, explainers, and social videos from scratch in code (HTML/CSS/GSAP/SVG + Arabic RTL) to MP4 locally via Hayula Video Studio or HyperFrames.
---

# Hayula Video Studio — Motion Graphics & Code-to-Video

Create studio-grade brand promos, product launches, explainers, kinetic typography, data animations, and vertical Shorts (`16:9`, `9:16`, `1:1`, `4K`) completely in code — rendered deterministically on the user's machine with zero watermarks or mandatory cloud APIs.

## When to route to a sibling skill
- **Pure-code 3D animated story/cartoon (no Blender):** load `video-3d-director`.
- **Editing/cutting existing raw footage (clips, silence removal, captions, B-roll):** load `video-montage`.
- **HeyGen HyperFrames CLI, sub-compositions, batch JSON rendering, or Premiere/DaVinci export:** load `hyperframes-studio`.

## 6-Step Studio Workflow

1. **Check Environment Once**
   ```bash
   hayula video doctor
   ```
   Confirm `ffmpeg` and `playwright` (or `hyperframes`) are available.

2. **Direction Brief (before writing code)**
   Lock down:
   - Goal, audience, language (`ar` RTL or `en` LTR), duration (typically 10–60 s), aspect ratio (`16:9`, `9:16`, `1:1`), and FPS (`30` default, `60` for fast UI motion).
   - Beat sheet: 3–6 crisp scenes with exact start/end times (`0.0s–3.5s` Hook, `3.5s–7.5s` Proof/UI/Stats, `7.5s–10.0s` CTA).
   - Visual system: 1 dark or editorial canvas, 1 primary accent, 1 secondary accent, max 2 font families (`Cairo` / `Noto Sans Arabic` for Arabic RTL; `Inter` / `Space Grotesk` for English).

3. **Scaffold & Settings-First Architecture**
   Start from a clean project under `videos/<slug>/`:
   ```bash
   hayula video init my-launch --template motion-promo-ar --aspect 16:9 --lang ar --title "عنوان الفيديو"
   ```
   **Settings rule (inspired by `claude-video-studio`):** Keep every headline, subtitle, stat, color, duration, and audio cue in `settings.js` (one value per line with plain comments) so a non-developer can edit the video in Hayula Dashboard or any text editor and re-render cleanly.

4. **Deterministic Seek Contract (Mandatory)**
   Never rely on `setInterval` or un-paused `requestAnimationFrame` alone during rendering. Expose:
   - `window.__hayulaSeek(seconds)` (and `window.__hf = { seek, duration }` for HyperFrames compatibility) so frame `i` renders deterministically at `t = i / fps`.
   - Set `dir="rtl"` and `lang="ar"` on `<html>` for Arabic; use CSS logical properties (`inset-inline`, `text-align: start`) and avoid clipping Arabic ascenders/descenders (`line-height >= 1.25`).
   - Prefer self-contained CSS/Canvas/SVG (or locally bundled GSAP) so offline rendering never stalls waiting on external CDNs.

5. **Look-Test Approval Gate (before full MP4 render)**
   Render 1–3 keyframe stills first to catch typography, RTL alignment, contrast, or overflow issues in seconds:
   ```bash
   hayula video still videos/my-launch --at 1.5 --out videos/my-launch/renders/still_hook.png
   hayula video still videos/my-launch --at 5.0 --out videos/my-launch/renders/still_cards.png
   ```

6. **Audio, Full Render & Visual QA**
   - Optional local voiceover (free Arabic/English neural voices via `edge-tts`, or ElevenLabs/OpenAI when API keys exist):
     ```bash
     hayula video tts "مرحباً بكم في هيولى استوديو الفيديو" --lang ar --out videos/my-launch/assets/voice.mp3
     ```
     Point `audio.voiceover` / `audio.music` in `settings.js` to the relative paths, then run `node videos/my-launch/sync-audio.mjs videos/my-launch` if exporting via HyperFrames.
   - Render MP4:
     ```bash
     hayula video render videos/my-launch --out videos/my-launch/renders/final.mp4
     ```
   - Verify playability, codec (`yuv420p` H.264), duration, resolution, real frame motion (not frozen), and generate a visual contact sheet:
     ```bash
     hayula video verify videos/my-launch/renders/final.mp4 --contact-sheet videos/my-launch/renders/qa_sheet.png
     ```
   - You can also run the bundled validator script directly: `python scripts/validate.py --json <video.mp4>`.

## Craft Rules
- Keep on-screen copy scannable: max 6–9 words per headline, generous margins (safe zones: 10% top/bottom on `9:16` for Shorts/Reels UI).
- Stagger card/element entrances by `0.15s–0.25s` with cubic ease-out; avoid harsh linear motion.
- Never claim a video is finished without running `hayula video verify` and checking that `valid: true` and `motion_score >= 1.0`.
