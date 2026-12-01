# Ana — AI Holographic Desktop Companion, Voice Assistant & Digital Forensics Agent (v1.0)

**Ana** is an open-source, Windows-first **AI holographic desktop companion** built with **PyQt6**, **multi-provider LLMs** (Gemini, NVIDIA NIM, OpenAI, OpenRouter, Groq, Anthropic Claude, Ollama), **Groq Whisper / Vosk speech recognition**, and **Edge / Gemini / SAPI neural voice synthesis**.

Designed with a lifelike animated hologram that talks, blinks, ducks under the taskbar, auto-hides for fullscreen apps/videos, and listens in real time, Ana combines emotional companionship with **deep PC hardware diagnostics**, **digital forensics**, **metadata inspection & stripping**, **AI background removal**, **file conversion**, **human-like browser automation**, and **real-time voice-to-text dictation**.

---

## Key Features

### 1. Lifelike Holographic Companion & Smart Screen Presence
- **Realistic Talking Animation (`ana/ui/hologram.py`)**: Multi-zone jaw/lip motion synced to audio amplitude, subtle head nods, natural eye-blink cycles, scanlines, and chromatic glitch transitions.
- **Zero-Friction Screen Space (`ana/ui/window.py`, `ana/ui/perch.py`)**:
  - **Fullscreen Auto-Hide**: Automatically ducks out of the way when watching YouTube, movies, or gaming in fullscreen, and reappears when you exit.
  - **Taskbar Tuck & Window Perching**: Tuck Ana under the taskbar or perch her on the active window's top-right edge.
  - **Focus-Safe & Capture-Hidden**: Uses `WS_EX_NOACTIVATE`, optional click-through mode, and `WDA_EXCLUDEFROMCAPTURE` (hide from screen shares/recordings).
  - **Holographic Screen Ink (`ana/ui/ink_overlay.py`)**: Draws neon cyan/magenta arrows, circles, boxes, and labels directly over your desktop.

### 2. Multilingual Voice Pipeline, Accents & Real-Time Dictation
- **Understands Accents & Languages**: Tuned for **Pakistani English**, **Indian English**, **Asian English**, **Hindi**, **Urdu**, and **Hinglish**—and always replies naturally in **English or Hinglish**.
- **Immediate `"Stop"` Barge-In (`ana/voice/wakeword.py`)**: Say `"stop"` anytime mid-sentence and Ana immediately stops speaking and listens, tracking what portion you heard in memory.
- **Voice-to-Text Dictation (`ana/voice/dictation.py`)**: Say `"Ana, you write for me"` and speak—Ana types/pastes your speech live into any focused app until you say `"stop writing"`.
- **Smart Turn-Taking & Streaming TTS (`ana/voice/smart_turn.py`, `ana/audio/voice_out.py`)**: Sentence-level TTS prefetching with generation-counter cancellation and optional Silero VAD / Smart Turn v3 ONNX support.

### 3. Deep PC Hardware Diagnostics & Digital Forensics
- **System Specs, Storage Health & Temps (`ana/actions/system_specs.py`)**: Inspects CPU load/clock/temp, GPU name/VRAM/temp (`nvidia-smi`), RAM, SMART physical disk health, wear, and drive temperatures.
- **Digital Forensics (`ana/actions/forensics.py`)**: Computes `MD5`/`SHA256` hashes, Shannon entropy, magic-byte file signature verification (catching spoofed extensions), MACB timestamps, ASCII string extraction, and active TCP/listening socket inspection.
- **Metadata Reader & Stripper (`ana/actions/metadata_ops.py`)**: Reads and cleanly strips EXIF/XMP/PNG info from images, metadata from PDFs, and tags from audio files.

### 4. Desktop Agency, Vision & Multi-Model AI
- **Files, Media & Clipboard (`ana/actions/file_ops.py`, `ana/actions/organize_files.py`)**: Create folders, copy/paste to active window, remove image backgrounds (`rembg`), convert image/document/media formats, search files (`rapidfuzz`), organize folders with preview + undo, and Recycle Bin-safe deletion.
- **Human-Like Browser Automation (`ana/actions/browser_agent.py`)**: Playwright-powered navigation, typing, searching, and scrolling.
- **Multimodal Screen Vision & Lookout (`ana/actions/screen_vision.py`, `ana/core/lookout.py`)**: `"What's on my screen?"`, clipboard explanation, background pixel-diff Lookout alerts, and `FocusGuard` nudges.
- **Multi-Model Provider Hub (`ana/core/providers.py`)**: Connect **Google Gemini** (multi-key pool), **NVIDIA NIM**, **OpenAI / OpenAI-compatible**, **OpenRouter**, **Groq**, **Anthropic Claude**, or local **Ollama**.
- **Persistent Memory & FTS5 Archive (`ana/core/memory.py`, `ana/core/history_db.py`, `ana/ui/dashboard.py`)**: SQLite FTS5 full-text conversation search, rolling session summaries, editable memory in the Wallace Archive Dashboard, and unified `ActionTimeline` undo.

---

## Quick Start (Windows)

```powershell
git clone https://github.com/rafayshhh/Ana.git
cd Ana

# 1. Create & activate Python 3.12+ virtual environment
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Configure API keys
copy .env.example .env
# Add GEMINI_API_KEY (and optional GROQ_API_KEY, OPENAI_API_KEY, etc.)

# 3. Launch Ana
.\.venv\Scripts\python.exe main.py
```

Or use the 1-click batch scripts: `2_install_requirements.bat` -> `3_setup_api_keys.bat` -> `4_run_ana.bat`.

---

## Example Voice & Text Commands

| Category | Example Commands |
| :--- | :--- |
| **System & Forensics** | `"Check my system specs"`, `"Check storage health and CPU temperature"`, `"Forensic inspect report.pdf"`, `"Network forensics"` |
| **Metadata** | `"Read metadata of photo.jpg"`, `"Strip metadata from photo.jpg"` |
| **Files & Media** | `"Create folder Projects in Desktop"`, `"Remove background of avatar.png"`, `"Convert photo.png to jpg"`, `"Organize my downloads"` |
| **Dictation & Clipboard** | `"Ana, you write for me"` / `"Stop writing"`, `"Copy this ..."`, `"Paste"`, `"Explain what I copied"` |
| **Browser & Screen** | `"In browser search python asyncio"`, `"What's on my screen?"`, `"Draw a circle"`, `"Tell me when download finishes"` |
| **Memory & Control** | `"What did we talk about yesterday?"`, `"Open dashboard"`, `"Undo last action"`, `"What song is playing?"`, `"Stop"` |

---

## Documentation
- [Architecture & Module Overview](docs/ARCHITECTURE.md)
- [Actions & Safety Model](docs/ACTIONS_AND_SAFETY.md)
- [Digital Forensics, Metadata & System Diagnostics](docs/FORENSICS_AND_SYSTEM.md)
- [Configuration Reference](docs/CONFIGURATION.md)
- [Voice, Audio & Dictation Pipeline](docs/VOICE_AND_AUDIO.md)
- [Hologram & Desktop UI](docs/HOLOGRAM_AND_UI.md)
- [Testing & Troubleshooting](docs/TESTING_AND_TROUBLESHOOTING.md)

---

## Testing & Verification

```powershell
.\.venv\Scripts\python.exe tests\test_parser.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
.\.venv\Scripts\python.exe -m compileall -q main.py ana tests tools
.\.venv\Scripts\python.exe -m ruff check .
```
