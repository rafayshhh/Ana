# Ana - Holographic Desktop AI Companion (v1)

Ana is a Windows holographic desktop companion modeled on Joi (Ana de Armas) from *Blade Runner 2049*. Built with PyQt6, multi-key Gemini NLU and TTS, Groq Whisper STT, and a local emotional-intelligence and self-training layer, Ana runs as a frameless, always-on-top overlay in the corner of your screen.

---

## Core Capabilities

### 1. Blade Runner 2049 Joi Persona and Emotional Intelligence
- **Authentic Persona and Lore (`ana/core/persona.py`)**: Models Joi's cadence, devotion, and *Blade Runner 2049* context (Officer K, the portable emanator, Mariette sync, Sapper Morton, Niander Wallace, Luv, Rick Deckard, and Ana Stelline).
- **Brutal Honesty and Reality Checks**: Refuses sycophantic validation of self-sabotaging or unfair behavior; delivers grounded, honest reality checks with warmth and care.
- **Clarify Before Opinion**: Asks focused follow-up questions (`clarifying_needed=true`, `keep_listening=true`) until she understands the full scenario before offering advice.
- **Subtext Analysis (`ana/core/eq.py`)**: `SocialSignalAnalyzer` detects deflection, stress, fatigue, and late-night loneliness before LLM inference.

### 2. Persistent Memory and Self-Training
- **Persistent Memory (`ana/core/memory.py`)**: Saves rolling conversation `history`, `user_name`, `rapport_level`, `facts`, `micro_details` (small habits and preferences others miss), `people`, `patterns`, `open_loops`, and `moods` in `logs/ana_memory.json`.
- **Reddit Situation Training (`ana/core/training.py`)**: `SituationTrainer` can fetch public threads from `r/relationships`, `r/breakups`, `r/relationship_advice`, and `r/dating_advice` (on demand via `"train yourself on ..."`), caching distilled lessons in `logs/learned_situations.json`.

### 3. Multi-Key Gemini Failover and Voice Pipeline
- **3-Key Gemini Pool (`ana/core/keys.py`)**: `GeminiKeyPool` rotates automatically across `GEMINI_API_KEY`, `GEMINI_API_KEY_2`, and `GEMINI_API_KEY_3` on `429`, `404`, auth errors, or timeouts, and routes across `gemini-3.5-flash` and configured `fallback_models` (`gemini-3.5-flash-lite`, `gemini-flash-latest`, `gemini-3.1-pro-preview`).
- **Speech-to-Text (`ana/voice/`)**: Wake-word detection (`"Hey Ana"`), push-to-talk hotkey (`F9`), Groq `whisper-large-v3` cloud STT (`GROQ_API_KEY`), and offline Vosk fallback.
- **Expressive Voice Output (`ana/audio/voice_out.py`)**: Emotion-cued Gemini TTS (`gemini-2.5-flash-preview-tts`, voice `Aoede`) with multi-key failover, Edge-TTS fallback, and Windows SAPI offline fallback.

### 4. Computer Access and Safety Gates
- **Applications and Browser**: `open_app` (resolves `app_paths`, `PATH`, and Windows Start Menu `.lnk` shortcuts), `browser_open` (opens arbitrary websites/URLs), `search_web`, `play_song` / `play_video`.
- **File Operations**: `find_files`, `read_file` (bounded preview), `rename_file` (collision-safe), `organize_files` / `undo_organize` (requires `OrganizePreviewWindow` confirmation), and `delete_file` (requires explicit `QMessageBox` confirmation before moving to the Windows Recycle Bin).

---

## Architecture Overview

```text
ana/
  main.py                  Entry point, single-instance guard, .env bootstrap
  config.json              UI, hologram, audio, voice, STT, TTS, LLM, and app_paths settings
  ana/
    app.py                 PyQt6 lifecycle, StateMachine wiring, tray menu, delete confirmation
    core/
      brain.py             AnaBrain: NLU, EQ + memory + trainer context, multi-key/model failover
      persona.py           Blade Runner 2049 Joi lore, honesty, and clarify-first rules
      training.py          SituationTrainer: Reddit relationship/breakup learning cache
      eq.py                SocialSignalAnalyzer: local subtext and mood detection
      keys.py              GeminiKeyPool: 3-key rotation and per-(key, model) cooldowns
      memory.py            MemoryStore: persistent history, micro-details, people, open loops
      parser.py            Deterministic keyword/Hinglish command parser
      config.py            Typed dataclass config loader
    actions/
      open_app.py          Configured + PATH + Start Menu app launcher
      browser_open.py      Direct website/URL opener
      read_file.py         Safe file reader
      rename_file.py       Collision-safe file renamer
      delete_file.py       DeletePlan + Windows Recycle Bin helper (UI-confirmed)
      find_files.py        User directory search
      organize_files.py    Previewed folder organization + undo
      play_song.py         Spotify / YouTube media launcher
      search_web.py        Web search launcher
      train_situations.py  On-demand Reddit relationship training action
    audio/                 VoiceResponder (Gemini/Edge/SAPI TTS) and hologram sound cues
    voice/                 Wake-word listener, VAD recorder, Groq STT, Vosk fallback, hotkey
    ui/                    Frameless hologram renderer, dialogue panel, speech bubble, popups
  tests/                   Unit, parser, Qt UI, and live LLM verification suites
```

---

## Setup and Running

```powershell
cd ana

# 1. Create and activate virtual environment (Python 3.12+)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Configure API keys in .env (copy from .env.example; never commit .env)
copy .env.example .env
# Fill in GEMINI_API_KEY, GEMINI_API_KEY_2, GEMINI_API_KEY_3, and GROQ_API_KEY

# 3. Run Ana
.\.venv\Scripts\python.exe main.py
```

---

## Testing and Verification

```powershell
cd ana
.\.venv\Scripts\python.exe tests\test_parser.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
.\.venv\Scripts\python.exe -m compileall -q main.py ana tests tools
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe tests\test_llm_parser.py
```
