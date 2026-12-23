---
name: voice-tts-stt
description: Build speech-to-text (Whisper) and text-to-speech (Kokoro/Piper) voice pipelines.
---

# Voice (STT / TTS) Workflow

1. **Audio Hygiene:** Normalize input audio to 16kHz mono WAV (`ffmpeg -ar 16000 -ac 1`) before transcription.
2. **STT:** Use Whisper (`faster-whisper` or `whisper.cpp`) with explicit language hints (`ar`, `en`) when known.
3. **TTS:** Keep chunks sentence-sized for low latency, strip markdown/URLs before synthesis, and verify output playback.
