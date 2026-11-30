# Configuration Reference

Ana is configured through `config.json` (structural settings), `.env` (secrets), and `data/` (runtime state).

---

## 1. Environment Variables (`.env`)

Create `ana/.env` (gitignored) for sensitive credentials:

```env
GEMINI_API_KEY=your_google_gemini_api_key_here
```

- `GEMINI_API_KEY` is loaded via `python-dotenv` at startup in `main.py` / `ana/core/config.py`.
- If `GEMINI_API_KEY` is missing or hits quota limits (`429 RESOURCE_EXHAUSTED`), Ana automatically falls back to deterministic command parsing + `_offline_fallback()` conversational replies.

---

## 2. `config.json` Schema (`ana/core/config.py`)

`Config.load()` reads `config.json` into typed dataclasses (`VoiceSettings`, `LlmSettings`, `UiSettings`, `ActionSettings`, `AutostartSettings`):

### `voice` (`VoiceSettings`)
- `enabled` (`bool`): Enable microphone listening.
- `wake_word` (`str`): Wake phrase (default `"hey ana"`).
- `wake_threshold` (`float`): Detection sensitivity (`0.0`–`1.0`).
- `hotkey` (`str`): Global push-to-talk / summon shortcut (e.g. `"ctrl+space"`).
- `tts_voice` (`str`): `edge-tts` voice identifier (e.g. `"en-US-AriaNeural"`).
- `whisper_model` (`str`): `faster-whisper` model size (e.g. `"base.en"`).
- `device_index` (`int | null`): Specific input device index from `tests/list_microphones.py`, or `null` for system default.

### `llm` (`LlmSettings`)
- `enabled` (`bool`): Toggle Gemini conversational/NLU brain.
- `model` (`str`): Gemini model ID (e.g. `"gemini-2.5-flash"`).
- `temperature` (`float`): Response creativity (`0.0`–`1.0`).
- `max_tokens` (`int`): Max output tokens per turn.

### `ui` (`UiSettings`)
- `hologram_size` (`int`): Width/height of the hologram canvas in pixels.
- `margin_right` / `margin_bottom` (`int`): Screen-edge offsets.
- `always_on_top` (`bool`): Keep overlay above normal windows.

### `autostart` (`AutostartSettings`)
- `enabled` (`bool`): Register/unregister Windows startup entry via `ana/core/autostart.py`.

---

## 3. Runtime Directories

- `logs/ana.log`: Rotating application log (`ana/core/log.py`).
- `data/memory.json`: Persistent companion memory, user facts, and open loops.
- `assets/portraits/`: Holographic portrait images mapped to emotional states.
