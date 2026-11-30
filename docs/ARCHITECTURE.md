# Ana — Architecture & Module Overview

Ana is structured as a modular desktop application with a strict separation between **background workers** (audio capture, wake-word detection, STT, TTS, LLM inference, action execution) and the **PyQt6 UI thread**.

---

## 1. High-Level Component Diagram

```text
                       ┌───────────────────────────────┐
                       │      main.py / ana/app.py     │
                       │  App lifecycle, State, Tray   │
                       └───────┬───────────────┬───────┘
                               │ Qt Signals    │ Commands
             ┌─────────────────▼───┐       ┌───▼─────────────────┐
             │   Voice & Audio     │       │   Core & Brain      │
             │  wake_listener.py   │       │  parser.py (fast)   │
             │  listener.py (VAD)  │       │  eq.py (Social EQ)  │
             │  speech.py / cloud  │       │  memory.py (JSON)   │
             │  voice_out.py (TTS) │       │  brain.py (Gemini)  │
             └─────────────────────┘       │  runner.py (Thread) │
                                           └───┬─────────────────┘
                                               │ Results / Preview
                       ┌───────────────────────▼───────┐
                       │         PyQt6 Overlay UI      │
                       │  window.py     hologram.py    │
                       │  dialogue.py   bubble.py      │
                       │  results.py    organize_...   │
                       └───────────────────────────────┘
```

---

## 2. State Machine (`ana/core/state.py`)

Ana operates around four primary states managed in `ana/app.py`:

- **`State.IDLE`**: Hologram breathes gently; `WakeListener` and global hotkey wait for activation.
- **`State.LISTENING`**: Triggered by `"Hey Ana"`, `Ctrl+Space`, or `keep_listening=True` after a conversational turn. `MicBadge` glows and `Listener` records until speech ends.
- **`State.THINKING`**: `CommandParser` checks deterministic intents; if unmatched, `AnaBrain` runs `SocialSignalAnalyzer` + Gemini NLU (or `_offline_fallback`).
- **`State.SPEAKING`**: `VoiceResponder` synthesizes and plays the reply while `HologramWidget` animates audio-reactive glow. Leaving `State.SPEAKING` immediately calls `tts.stop()` to prevent overlapping audio.

---

## 3. Threading & Signal Rules

- **UI Thread**: Owns `AnaWindow`, `HologramWidget`, `DialoguePanel`, `CommandInput`, and `QMediaPlayer`.
- **Worker Threads**: `WakeListener`, `Listener`, `SpeechRecognizer`, `AnaBrain`, and `ActionRunner` run off the main thread and communicate strictly via Qt signals (`pyqtSignal`).
- **Error Resilience**: Non-fatal errors (API `429`, audio lock `OSError`, action failures) are logged to `logs/ana.log` via `ana/core/log.py` and never crash the UI event loop.

---

## 4. Directory & Module Map

- `main.py` — Entry point, `.env` loading, single-instance/tray startup.
- `ana/app.py` — Wires `State`, `AnaWindow`, `AnaBrain`, `ActionRunner`, voice pipeline, and `VoiceResponder`.
- `ana/core/` — `config.py`, `state.py`, `eq.py` (`SocialSignalAnalyzer`), `memory.py`, `brain.py` (`AnaBrain`), `parser.py`, `runner.py`, `autostart.py`, `log.py`.
- `ana/actions/` — `base.py`, `open_app.py`, `play_song.py`, `search_web.py`, `find_files.py`, `organize_files.py`.
- `ana/voice/` — `wakeword.py`, `wake_listener.py`, `listener.py`, `speech.py`, `cloud_stt.py`, `gain.py`, `hotkey.py`.
- `ana/audio/` — `voice_out.py` (`VoiceResponder`), `sounds.py`.
- `ana/ui/` — `window.py`, `hologram.py`, `dialogue.py` (`DialoguePanel`), `bubble.py`, `command_input.py`, `mic_badge.py`, `results.py`, `organize_preview.py`, `theme.py`.
- `ana/tools/selftest.py` — Runtime self-diagnostics.
