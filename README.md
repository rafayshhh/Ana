# Ana — Holographic Desktop AI Companion

**Ana** is a Windows desktop AI companion inspired by *Blade Runner 2049*, built with **PyQt6**, **Gemini NLU**, **Whisper / Cloud STT**, **Edge-TTS**, and a **local emotional-intelligence layer**. She lives as a frameless, always-on-top holographic overlay in the corner of your screen, responds to `"Hey Ana"` or `Ctrl+Space`, remembers personal context and open loops, and performs safe desktop actions.

---

## Features

- **Holographic Overlay (`ana/ui/`)**: Frameless transparent PyQt6 window with emotion-reactive holographic portraits, translucent floating chat bubbles (`DialoguePanel`), command input bar, and system tray controls.
- **Emotional Intelligence (`ana/core/eq.py`, `ana/core/memory.py`, `ana/core/brain.py`)**: Detects subtext, deflection, stress, and warmth via `SocialSignalAnalyzer`; maintains persistent user facts and open loops in `data/memory.json`; modulates voice tone and `keep_listening` continuity.
- **Voice & Speech (`ana/voice/`, `ana/audio/`)**: Hands-free `"Hey Ana"` wake word (`openwakeword`), global hotkey (`Ctrl+Space`), `faster-whisper` / cloud STT, and emotion-styled `edge-tts` playback with immediate interruption support.
- **Safe Desktop Actions (`ana/actions/`)**: Open apps, play music, search the web, find files with interactive results, and organize cluttered folders with a mandatory dry-run preview (`OrganizePreviewDialog`).

---

## Quick Start

```powershell
cd ana

# 1. Create/activate virtual environment and install dependencies
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Configure your Gemini API key in .env (gitignored)
echo GEMINI_API_KEY=your_api_key_here > .env

# 3. Launch Ana
.\.venv\Scripts\python.exe main.py
```

---

## Documentation Index

Explore the full documentation suite in `docs/`:

1. [Architecture & Module Overview](docs/ARCHITECTURE.md) — System topology, state machine, threading model, and module map.
2. [Emotional Intelligence & Social Engineering](docs/EMOTIONAL_INTELLIGENCE.md) — `SocialSignalAnalyzer`, structured memory, `AnaBrain`, and offline empathy fallbacks.
3. [Hologram & Desktop UI](docs/HOLOGRAM_AND_UI.md) — Transparent PyQt6 overlay, `HologramWidget`, `DialoguePanel`, and action popups.
4. [Voice, Audio & Speech Pipeline](docs/VOICE_AND_AUDIO.md) — Wake word, global hotkey, VAD/gain, Whisper STT, and `VoiceResponder` TTS.
5. [Actions & Safety Model](docs/ACTIONS_AND_SAFETY.md) — Intent parsing, `ActionRunner`, supported actions, and non-destructive guarantees.
6. [Configuration Reference](docs/CONFIGURATION.md) — `.env` secrets, `config.json` schema, and runtime data directories.
7. [Testing & Troubleshooting](docs/TESTING_AND_TROUBLESHOOTING.md) — Running tests, `ruff` checks, mic diagnostics, and common fixes.
