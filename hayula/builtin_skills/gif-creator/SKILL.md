---
name: gif-creator
description: Create lightweight, smooth animated GIFs using Python (Pillow/imageio) or ffmpeg.
---

# Animated GIF Creator

1. **Constraints:** Keep dimensions compact (e.g., `480px`–`640px` wide), frame rate `12–20 fps`, and file size under `2–5 MB` for chat/web sharing.
2. **Smooth Motion:** Use easing functions (ease-in-out) and clean looping frames.
3. **Optimize:** Quantize palette (`optimize=True` or `ffmpeg palettegen/paletteuse`) and verify the final GIF size and loop.
