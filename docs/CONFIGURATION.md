# Configuration Reference

Ana is configured through `config.json` (structural settings), `.env` (secrets), and `data/` (runtime state).

---

## 1. Environment Variables (`.env`)

Create `ana/.env` (gitignored; see `.env.example`) for sensitive credentials:

```env
GEMINI_API_KEY=your_primary_gemini_api_key
GEMINI_API_KEY_2=your_second_gemini_api_key
GEMINI_API_KEY_3=your_third_gemini_api_key
GROQ_API_KEY=your_groq_api_key
```

- `GEMINI_API_KEY`, `GEMINI_API_KEY_2`, and `GEMINI_API_KEY_3` (or comma-separated `GEMINI_API_KEYS`) are managed by `GeminiKeyPool` (`ana/core/keys.py`).
- If one Gemini key hits `429 RESOURCE_EXHAUSTED`, auth failure, or timeout, Ana automatically shifts to the next healthy key in the same turn across `AnaBrain`, Gemini TTS, and Hinglish romanization.
- `GROQ_API_KEY` powers fast `whisper-large-v3` speech-to-text in `ana/voice/cloud_stt.py`.
- If all Gemini keys and fallback models are unavailable, Ana falls back seamlessly to deterministic command parsing + `_offline_fallback()`.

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
- `model` (`str`): Primary Gemini model ID (default `"gemini-3.5-flash"`).
- `fallback_models` (`list[str]`): Ordered fallback models (default `["gemini-3.5-flash-lite", "gemini-flash-latest", "gemini-3.1-pro-preview"]`) tried across the key pool if the primary model exhausts quota.
- `timeout_s` (`float`): Per-request timeout in seconds.
- `cache_size` (`int`): Offline LRU cache size.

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
