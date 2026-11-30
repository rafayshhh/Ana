# Testing & Troubleshooting

---

## 1. Running the Test Suite

Always run commands using the project virtual environment (`ana/.venv/Scripts/python.exe`):

```powershell
cd ana

# Deterministic parser tests
.\.venv\Scripts\python.exe tests\test_parser.py

# Full unit test suite (core, EQ, memory, actions, Qt UI, voice)
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v

# Live Gemini NLU integration check (requires GEMINI_API_KEY in .env)
.\.venv\Scripts\python.exe tests\test_llm_parser.py

# Bytecode compile & lint checks
.\.venv\Scripts\python.exe -m compileall -q main.py ana tests tools
.\.venv\Scripts\python.exe -m ruff check .
```

> **Note:** Qt UI tests in `tests/test_qt_ui_and_voice.py` automatically configure `QT_QPA_PLATFORM=offscreen` so they run headlessly without needing a physical display.

---

## 2. Diagnostic Utilities

- **Built-in self-test**: `.\.venv\Scripts\python.exe -m ana.tools.selftest` checks config loading, audio devices, TTS, and LLM connectivity.
- **List microphones**: `.\.venv\Scripts\python.exe tests\list_microphones.py` prints all `sounddevice` input indices.
- **Live mic meter**: `.\.venv\Scripts\python.exe tools\mic_meter.py` displays real-time RMS input levels to tune `voice.device_index` and gain.

---

## 3. Common Issues & Fixes

### `ModuleNotFoundError: No module named 'PyQt6'`
Ensure you are running `.\.venv\Scripts\python.exe main.py` rather than global `python`. Re-install dependencies if needed:
```powershell
.\.venv\Scripts\pip.exe install -r requirements.txt
```

### Gemini `429 RESOURCE_EXHAUSTED`
Free-tier Gemini API keys have strict per-minute and daily request limits. When exhausted, `AnaBrain` logs the warning to `logs/ana.log` and switches seamlessly to `_offline_fallback()` + deterministic command parsing. Wait for quota reset or switch to a billed key in `.env`.

### Windows TTS Temp File `PermissionError`
Windows Media Foundation can briefly lock `.mp3` files after playback stops. `VoiceResponder._cleanup_file()` catches `OSError` cleanly so cleanup never crashes the audio thread.

### Microphone Not Responding
1. Run `.\.venv\Scripts\python.exe tests\list_microphones.py` to find your active mic index.
2. Set `voice.device_index` in `config.json`.
3. Verify levels with `.\.venv\Scripts\python.exe tools\mic_meter.py`.
