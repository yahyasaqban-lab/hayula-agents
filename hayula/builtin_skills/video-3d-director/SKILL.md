---
name: video-3d-director
description: Direct and render cinematic 3D animated films and 3D cartoon Shorts purely in code (Three.js / procedural 3D Canvas, no Blender or paid AI video required) with look-test still approval, camera choreography, voiceover, and frame-by-frame MP4 rendering.
---

# Hayula 3D Film Director — Code-Only 3D Cinema & Cartoons

Direct a 3D animated short film or vertical 3D cartoon Short (`16:9` cinematic or `9:16` Shorts) drawn **100% by code** — no Blender, no After Effects, no paid AI video generator required (optional Blender Python export is supported only if the user explicitly asks and `blender` is installed).

## 7 Checked Production Stages

1. **Story & Shot Plan**
   - Start small if unspecified: 10–30 s, 1–2 characters/heroes, 1–2 locations, 3–6 shots.
   - Write a concise shot table: `Shot # | Time (s) | Camera (wide/dolly/orbit/close-up) | Action | Dialogue/Caption | SFX`.

2. **Scaffold the 3D Project**
   ```bash
   hayula video init my-3d-film --template cinema-3d-scene --aspect 16:9 --lang ar --title "اسم الفيلم"
   ```
   - The starter includes a zero-dependency deterministic 3D projection engine on `<canvas>` (works even in headless environments without GPU drivers).
   - For richer PBR materials, shadows, and articulated cartoon characters when Chromium WebGL/SwiftShader is available, upgrade `index.html` to bundle **Three.js** (`three.module.min.js` saved locally under `assets/` so renders stay offline and fast).

3. **Build Hero Asset & Lighting First (Look-Test Stage)**
   - Construct procedural geometry (low-poly stylized characters, architectural sets, vehicles, props) with a clear 3-point + rim lighting rig and cohesive color palette.
   - Add cinematic framing (2.39:1 subtle letterbox bars for cinema, or full-bleed `9:16` for 3D cartoon Shorts).
   - **Mandatory Look-Test Approval:** Render 1–2 hero stills before animating all shots:
     ```bash
     hayula video still videos/my-3d-film --at 2.0 --out videos/my-3d-film/renders/look_test.png
     ```
     Present the still path to the user (or inspect via filmstrip) and confirm lighting, character silhouette, and Arabic/English caption placement.

4. **Deterministic Camera & Character Choreography**
   - Drive every transform, joint rotation, camera dolly/orbit, particle emitter, and subtitle cue strictly as a pure function of `t` inside `window.__hayulaSeek(t)`.
   - Never depend on frame deltas (`dt`) or wall-clock `Date.now()` — every frame at `t = frameIndex / fps` must be 100% reproducible.
   - Use smoothstep / cubic spline camera curves; avoid abrupt jumps unless cutting between shots.

5. **Voiceover, Captions & Sound Design**
   - Generate narration locally (`hayula video tts "..." --lang ar --out videos/my-3d-film/assets/voice.mp3`) or attach user audio.
   - Time `settings.js` captions and `audio.sfx` cues to key beats (camera cuts, impacts, reveals).

6. **Render to MP4**
   ```bash
   hayula video render videos/my-3d-film --out videos/my-3d-film/renders/film.mp4 --fps 30
   ```
   - For WebGL scenes on headless Linux, Hayula automatically passes SwiftShader WebGL flags to Chromium.

7. **Filmstrip & Motion QA**
   ```bash
   hayula video verify videos/my-3d-film/renders/film.mp4 --contact-sheet videos/my-3d-film/renders/qa_sheet.png
   ```
   - Confirm `valid: true`, `motion_score >= 1.0`, clean framing across all shots, and legible captions.
