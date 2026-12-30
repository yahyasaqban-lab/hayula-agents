---
name: hyperframes-studio
description: Build, preview, and render HeyGen HyperFrames HTML+GSAP video compositions, multi-scene sub-compositions, batch JSON data-driven renders, and editable Premiere/DaVinci timeline exports, with seamless fallback to Hayula's local renderer.
---

# HyperFrames Studio Integration for Hayula

[HyperFrames](https://github.com/heygen-com/hyperframes) (Apache-2.0) is an open-source "video as code" framework where HTML is the source of truth: elements carry timing attributes (`data-composition-id`, `data-start`, `data-duration`, `data-composition-src`) and a paused seekable timeline (GSAP or custom seek function) is stepped frame-by-frame into MP4 via FFmpeg.

## Quick Setup (Optional — When User Wants Official HyperFrames CLI)
Check availability first:
```bash
hayula video doctor
```
If Node.js + `npx` are installed, you can install official HyperFrames skills or run the CLI directly without global install:
```bash
npx --yes hyperframes --version
# Optional: pull official HeyGen HyperFrames agent skills into the project
npx --yes skills add heygen-com/hyperframes
```

## Scaffolding a HyperFrames-Compatible Project in Hayula
```bash
hayula video init promo-hf --template hyperframes-starter --aspect 16:9 --lang ar
```
Every Hayula Video Studio template already emits:
- `data-composition-id`, `data-width`, `data-height`, `data-fps`, `data-duration` on `#stage`
- `data-start` and `data-duration` on scene `<section>` elements
- `window.__hf = { seek, duration }` AND `window.__hayulaSeek`
- `settings.js` + `sync-audio.mjs` (writes static `<audio data-start="...">` tags required by HyperFrames)

## Rendering Modes
1. **Render with HyperFrames CLI:**
   ```bash
   node videos/promo-hf/sync-audio.mjs videos/promo-hf
   hayula video render videos/promo-hf --engine hyperframes --out videos/promo-hf/renders/final.mp4
   ```
2. **Offline / Zero-Node Fallback (Built-in Hayula Playwright+FFmpeg Renderer):**
   ```bash
   hayula video render videos/promo-hf --engine playwright --out videos/promo-hf/renders/final.mp4
   ```
3. **Interactive Studio Preview:**
   - Open the **Video Studio** tab in `hayula dashboard` to live-preview `index.html`, tweak `settings.js`, render look-test stills, and watch rendered MP4s in-browser.
   - Or run `npx --yes hyperframes dev videos/promo-hf` locally.

## Advanced HyperFrames Patterns
- **Sub-compositions:** Split long videos into per-scene HTML files (`scene-hook.html`, `scene-demo.html`, `scene-cta.html`) mounted into a master composition with `data-composition-src`.
- **Batch Personalized Videos:** Keep text/metrics in `settings.js` (or JSON rows) and iterate renders per row to produce localized Arabic/English or client-specific variants cleanly.
- **Audio Sync Rule:** Whenever `audio.voiceover`, `audio.music`, or `audio.sfx` changes in `settings.js`, re-run `node sync-audio.mjs <project_dir>` before calling HyperFrames render.
