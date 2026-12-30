---
name: video-montage
description: Edit and assemble raw video clips with FFmpeg and HTML motion-graphic overlays — auto-cut silences, generate visual filmstrips, color grade, burn synced Arabic/English captions, and mix music or voiceovers.
---

# Hayula Video Montage — Raw Footage Editing & Assembly

Turn raw camera recordings, screen captures, and B-roll clips into polished YouTube videos, Reels, or explainers — completely locally with FFmpeg, silence analysis, filmstrip visual review, and optional HTML/GSAP motion-graphic overlays.

## Montage Workflow

1. **Inspect Raw Footage First (never guess durations or codecs)**
   - Scaffold a montage workspace if starting fresh:
     ```bash
     hayula video init my-edit --template montage-project --aspect 16:9 --lang ar
     ```
   - Inspect every raw clip with `ffprobe` or Python `hayula.video_studio.probe_media(path)` to capture resolution, FPS, duration, and audio streams.
   - Generate a visual contact sheet so you can see scene changes without decoding every frame:
     ```bash
     hayula video filmstrip raw/clip1.mp4 --out videos/my-edit/renders/clip1_sheet.png --cols 4 --rows 3
     ```

2. **Remove Dead Air & Stutters (Auto-Cut Silence)**
   For talking-head, tutorial, or podcast clips:
   ```bash
   hayula video cut-silence raw/talking.mp4 --out videos/my-edit/raw/talking_clean.mp4 --noise-db -32 --min-silence 0.45 --pad 0.10
   ```
   Review the JSON output (`removed_duration`, `keep_segments`) before locking cuts.

3. **Transcribe & Build Synced Captions (Optional)**
   - If `faster-whisper` or `whisper` is installed (`hayula video doctor`), transcribe to word/phrase timestamps and save `captions/subtitles.srt` (UTF-8, Arabic RTL supported).
   - Keep social captions punchy (2–5 words per cue, high contrast outline, centered bottom safe zone).

4. **Author Declarative `edit_plan.json`**
   Edit `videos/<slug>/edit_plan.json` to define the full timeline:
   ```json
   {
     "schema": "hayula-montage-v1",
     "width": 1920,
     "height": 1080,
     "fps": 30,
     "lang": "ar",
     "color_grade": "cinematic",
     "clips": [
       { "source": "raw/intro_card.mp4", "start": 0.0, "end": 3.0, "speed": 1.0 },
       { "source": "raw/talking.mp4", "start": 0.5, "end": 28.0, "auto_cut_silence": true },
       { "source": "raw/broll_demo.mp4", "start": 2.0, "end": 9.0, "speed": 1.25, "mute": true }
     ],
     "captions_srt": "captions/subtitles.srt",
     "music": "assets/bgm.mp3",
     "music_volume": 0.20,
     "voiceover": ""
   }
   ```
   - Supported `color_grade` presets: `none`, `cinematic`, `warm`, `teal-orange`, `vivid`, `noir`, `hayula-dark`.
   - To splice custom **HTML/GSAP title cards, lower-thirds, or callouts** between footage clips: render the card with `hayula video render` at matching `width`/`height`/`fps` and include it directly in `clips`!

5. **Assemble & QA Verify**
   ```bash
   hayula video montage videos/my-edit/edit_plan.json --out videos/my-edit/renders/final_cut.mp4
   hayula video verify videos/my-edit/renders/final_cut.mp4 --contact-sheet videos/my-edit/renders/qa_sheet.png
   ```
   Confirm audio/video sync, zero black frames, proper aspect-ratio padding, and readable captions.
