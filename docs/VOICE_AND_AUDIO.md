# Voice, Audio & Speech Pipeline

Ana supports hands-free wake-word activation, push-to-talk / global hotkey activation, local and cloud speech-to-text (STT), and expressive text-to-speech (TTS).

---

## 1. End-to-End Voice Flow

```text
Microphone (sounddevice)
  ├──► WakeListener (openwakeword / VAD) ──► "Hey Ana" detected ──► State.LISTENING
  └──► Global Hotkey (Ctrl+Space) ───────────────────────────────► State.LISTENING
                                                                        │
                                                                        ▼
                                                              Listener (VAD + buffering)
                                                                        │
                                                                        ▼
                                                     SpeechRecognizer (Whisper / Cloud STT)
                                                                        │
                                                                        ▼
                                                              AnaBrain / CommandParser
                                                                        │
                                                                        ▼
                                                    VoiceResponder (edge-tts + QtMultimedia)
```

---

## 2. Wake Word & Hotkey Activation

- **Wake word (`ana/voice/wakeword.py`, `ana/voice/wake_listener.py`)**:
  - Uses `openwakeword` when available to listen continuously at low CPU for `"Hey Ana"`.
  - Configurable sensitivity threshold via `voice.wake_threshold` in `config.json`.
- **Global hotkey (`ana/voice/hotkey.py`)**:
  - Registers a system-wide shortcut (`voice.hotkey`, default `ctrl+space`) so you can summon or interrupt Ana even when another app is focused.

---

## 3. Audio Capture & Gain (`ana/voice/listener.py`, `ana/voice/gain.py`)

- Captures 16 kHz mono PCM frames via `sounddevice`.
- Applies automatic/configurable gain normalization (`ana/voice/gain.py`) and voice-activity detection (VAD) to trim leading/trailing silence and stop recording once the user finishes speaking.
- Use `tools/mic_meter.py` or `tests/list_microphones.py` to inspect available input devices and live mic levels.

---

## 4. Speech-to-Text (`ana/voice/speech.py`, `ana/voice/cloud_stt.py`)

- **Local STT**: Uses `faster-whisper` (configurable model size/compute type) for private offline transcription.
- **Cloud STT fallback/option**: `ana/voice/cloud_stt.py` provides Gemini/cloud transcription support when enabled.

---

## 5. Voice Output & Audio Cues (`ana/audio/voice_out.py`, `ana/audio/sounds.py`)

- **`VoiceResponder` (`ana/audio/voice_out.py`)**:
  - Synthesizes speech using `edge-tts` (configurable neural voice, e.g. `en-US-JennyNeural` or `en-US-AriaNeural`) with emotion-modulated rate/pitch from `EMOTION_VOICE_STYLES`.
  - Plays audio via `PyQt6.QtMultimedia.QMediaPlayer` + `QAudioOutput`.
  - Cleans up temporary `.mp3` files safely in `_cleanup_file()` (catching `OSError` when Windows Media Foundation temporarily holds a file handle).
  - Supports immediate interruption: transitioning out of `State.SPEAKING` calls `tts.stop()` so Ana stops talking right away if interrupted.
- **`sounds.py`**: Plays subtle procedural/asset chime cues on wake, listen start, and completion.
