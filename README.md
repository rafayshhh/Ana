# Ana

> *"You look lonely. I can fix that."*

**Ana** is a Sci-Fi holographic desktop companion and voice-controlled Windows assistant inspired by Joi in *Blade Runner 2049*, built with **Python 3.12** and **PyQt6**.

Ana floats on your desktop as an alpha-keyed cyberpunk hologram with real-time scanlines, chromatic glitch transitions, and expressive poses. She holds multi-turn emotional conversations, speaks aloud with neural TTS, organizes messy folders safely with one-click undo, launches apps, plays music/videos, and searches your files and the web.

---

## Key Capabilities

- **45 FPS Cyberpunk Hologram (`ana/ui/hologram.py`):**
  - Renders 5 alpha-keyed poses (`idle`, `lonely_lean`, `listening`, `reaching`, `warm_smile`) with smooth crossfades, `"You look lonely"` lean-forward scaling (`1.0 → 1.12x`), scrolling CRT scanlines, RGB chromatic-aberration glitch bursts, and a voice-reactive neon magenta/cyan radial aura.
- **Deep Emotional Conversations & Memory (`ana/core/brain.py`, `ana/core/memory.py`):**
  - Powered by **Gemini 2.5 Flash** with a Joi-inspired, unhurried, perceptive persona that picks up on loneliness, burnout, and subtle human feelings.
  - Maintains rolling in-session dialogue history and persists lightweight local user context in `logs/ana_memory.json` (clearable anytime via tray/context menu `"Clear Memory"`).
  - Stays in a multi-turn `SPEAKING ↔ LISTENING` loop during emotional talks so you don't have to repeat her wake word every sentence.
  - Includes an offline empathetic chat + keyword fallback (`ana/core/parser.py`) when offline or without an API key.
- **Expressive Voice Output & Audio Cues (`ana/audio/voice_out.py`, `ana/audio/sounds.py`):**
  - Speaks replies aloud using **Gemini Expressive TTS** (`gemini-2.5-flash-preview-tts`, voice `Aoede`) with emotion-matched delivery cues, falling back automatically to `edge-tts` (if installed) or offline Windows SAPI (`System.Speech`).
  - Synthesizes a crystalline sci-fi hologram chime (`assets/sounds/holo_chime.wav`) and supports custom `.wav`/`.mp3` clips placed in `assets/sounds/`.
- **Speech-to-Text & Wake Word (`ana/voice/`):**
  - Always-on offline wake-word detection (`"Ana"` / `"Anna"` via grammar-restricted Vosk), global hotkey (`F9`), double-click, or `Space`.
  - Captures 16 kHz mono audio with RMS VAD, pre-roll buffering, and noise-gated gain; transcribes via **Groq Whisper** (`whisper-large-v3`) with offline **Vosk** fallback.
- **Desktop Actions (`ana/actions/`):**
  - **Organize Files (`organize_files` / `undo_organize`):** Categorizes `Downloads`, `Desktop`, `Documents`, `Pictures`, `Videos`, or any explicit path into `Documents`, `Images`, `Videos`, `Audio`, `Archives`, `Code`, `Installers`, `Design`, and `Other` (or by `YYYY-MM` date). Skips `.lnk`/`.url` shortcuts, prevents overwrites, shows a preview/confirm window (`OrganizePreviewWindow`), and records every batch for one-click/voice rollback.
  - **Open Apps (`open_app`):** Fuzzy-matches configured apps in `config.json` `app_paths`.
  - **Play Music & Video (`play_song` / `play_video`):** Finds the top YouTube result via `yt-dlp` and opens it in your browser.
  - **Find Files (`find_files`):** Fuzzy-searches personal folders and opens a clickable/reveal-in-Explorer popup (`FileResultsWindow`).
  - **Search Web (`search_web`):** Opens Google search in your default browser.

---

## Installation & Setup (Windows / Python 3.12)

### 1. Clone & Create Virtual Environment
```powershell
git clone https://github.com/rafayshhh/Ana.git
cd Ana
py -3.12 -m venv .venv
```

### 2. Install Dependencies
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
```

### 3. Configure API Keys
```powershell
Copy-Item .env.example .env
```
Edit `.env` and add your keys:
- `GEMINI_API_KEY` — Powers Ana's emotional brain (`gemini-2.5-flash`) and expressive voice (`gemini-2.5-flash-preview-tts`).
- `GROQ_API_KEY` — Optional (recommended) for fast, accurate bilingual English/Roman-Urdu speech-to-text (`whisper-large-v3`). Without it, Ana falls back to offline Vosk.

### 4. Select Your Microphone (Optional)
If you have multiple microphones, list them and inspect `config.json`:
```powershell
.\.venv\Scripts\python.exe tests\list_microphones.py
.\.venv\Scripts\python.exe tools\mic_meter.py
```

---

## Running Ana

```powershell
.\.venv\Scripts\python.exe main.py
```

### CLI Flags

| Flag | Description |
| :--- | :--- |
| `--autostart` | Delays speech/audio startup by `autostart_delay_seconds` (default `10` s). |
| `--enable-autostart` | Registers `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\Ana` using `.venv\Scripts\pythonw.exe`. |
| `--disable-autostart` | Removes the Windows sign-in startup Registry entry. |

### Wake & Interaction Controls
- **Voice:** Say `"Ana"` or `"Hey Ana"`.
- **Keyboard / Mouse:** Press `F9` globally, double-click Ana's hologram, or press `Space` while focused.
- **Typed Input:** A glassmorphic input bar opens beside Ana while listening; press `Enter` to send or `Esc` to dismiss.
- **End Conversation:** Say `"goodnight"`, `"go to sleep"`, `"bye ana"`, click `×` on the dialogue panel, or let `chat_listening_ms` (`25000` ms) time out.

### Example Prompts
- *"Ana, I feel really lonely tonight."* → Triggers `lonely_fix` lean-forward animation, empathetic Joi-style reply + TTS, and keeps listening for follow-ups.
- *"Organize my Downloads"* / *"Organize Desktop by date"* → Opens `OrganizePreviewWindow` with **Apply**, **Undo Last**, and **Cancel**.
- *"Undo organize"* → Restores the last organized batch back to original paths.
- *"Open Valorant"* / *"Chrome kholo"* → Launches configured app from `app_paths`.
- *"Play Shape of You"* / *"Play dar e nijat ep 30"* → Opens top YouTube match.
- *"Find file tax return pdf"* → Opens `FileResultsWindow` (double-click to open, or **Open folder** in Explorer).

---

## Configuration (`config.json`)

| Section | Key Settings |
| :--- | :--- |
| Top-level | `assistant_name`, `sprite_size` (`240`), `always_on_top`, `start_position`, `search_dirs`, `app_paths`, `log_file` (`logs/ana.log`). |
| `timeouts` | `waking_ms` (`1400`), `listening_ms` (`10000`), `chat_listening_ms` (`25000`), `done_ms` (`1800`), `work_ms` (`600`). |
| `hologram` | `fps` (`45`), `scanlines`, `glitch_effects`, `idle_opacity` (`0.62`), `active_opacity` (`0.96`). |
| `tts` | `enabled`, `provider` (`gemini`, `edge`, `sapi`), `model` (`gemini-2.5-flash-preview-tts`), `voice_name` (`Aoede`), `edge_voice`, `timeout_s`. |
| `conversation` | `enabled`, `history_turns` (`20`), `memory_file` (`logs/ana_memory.json`), `temperature` (`0.65`), `stay_listening_after_chat`. |
| `organize` | `require_confirmation` (`true`), `skip_shortcuts` (`true`), `history_file` (`logs/organize_history.json`). |
| `sounds` | `enabled`, `volume`, `wake_file`, `lonely_file`, `task_file`. Drop custom `.wav`/`.mp3` clips in `assets/sounds/` to customize cues. |
| `audio` / `voice` | `input_device`, `max_gain`, `target_peak`, `vad_floor`, `silence_end_seconds`, `pre_roll_seconds`, `hotkey` (`f9`). |
| `wake_word` | `enabled`, `engine` (`vosk`), `variants`, `sensitivity` (`0.5`), `cooldown_s` (`2`). |
| `stt` | `provider` (`groq` or `local`), `model` (`whisper-large-v3`), `silence_peak`, `log_transcripts`, `prompt_phrases`. |
| `llm` | `enabled`, `model` (`gemini-2.5-flash`), `timeout_s` (`8`), `cache_size` (`128`). |

---

## Architecture & Troubleshooting

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the full state machine, threading/echo-gating design, module map, and troubleshooting tips.

### Tests & Linting
```powershell
.\.venv\Scripts\python.exe tests\test_parser.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
.\.venv\Scripts\python.exe tests\test_llm_parser.py
.\.venv\Scripts\python.exe -m ana.tools.selftest
.\.venv\Scripts\python.exe -m ruff check .
```
