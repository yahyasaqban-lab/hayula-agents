---
name: video-making
description: Plan, script, and render programmatic or edited videos (MP4/WebM) with ffmpeg or Remotion.
---

# Video Making Workflow

1. **Script & Storyboard:** Define target duration, aspect ratio (`16:9` or `9:16`), scene breakdown, and narration/captions.
2. **Generate Assets:** Create frames/scenes via HTML/Canvas, Manim, or Remotion, and audio via TTS or music tracks.
3. **Assemble:** Combine scenes, transitions, and audio cleanly with `ffmpeg` (explicitly matching frame rate and audio sync).
4. **Verify:** Check duration, resolution, and sample key frames with `ffmpeg` + image inspection.
