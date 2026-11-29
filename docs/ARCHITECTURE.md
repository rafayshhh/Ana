# Ana Architecture

## System Overview

Ana separates UI rendering, state transitions, audio I/O, LLM reasoning, and OS actions into decoupled layers connected by Qt signals and thread-safe queues.

```mermaid
flowchart TD
    User["User (Voice / F9 / Double-Click / Space / Typing)"]
    Win["AnaWindow + HologramRenderer (45 FPS QPainter)"]
    Panel["DialoguePanel + CommandInput + SpeechBubble"]
    OrgUI["OrganizePreviewWindow + FileResultsWindow"]
    SM["StateMachine (SLEEPING / WAKING / LISTENING / WORKING / SPEAKING / DONE)"]
    Wake["WakeWordListener (fex/ana-wakeword thread, Vosk grammar)"]
    Mic["VoiceListener (1-thread QThreadPool: Recorder + Groq/Vosk STT)"]
    TTS["VoiceResponder (1-thread QThreadPool: Gemini TTS / Edge / SAPI)"]
    Sound["SoundPlayer (QtMultimedia chimes & optional cues)"]
    Runner["CommandRunner (2-thread QThreadPool)"]
    Brain["AnaBrain (Gemini 2.5 Flash + Joi Persona + Offline Fallback)"]
    Mem["MemoryStore (Rolling deque + logs/ana_memory.json)"]
    Actions["Action REGISTRY (open_app, organize_files, undo_organize, find_files, play_song, search_web)"]

    User --> Win
    User --> Wake
    Wake -- "QueuedConnection -> wake()" --> SM
    Win -- "wake / command_entered / sleep" --> SM
    SM -- "state_changed" --> Win
    SM -- "state_changed" --> Sound
    SM -- "LISTENING" --> Mic
    SM -- "SLEEPING" --> Wake
    Mic -- "heard_command" --> SM
    SM -- "command_requested" --> Runner
    Runner --> Brain
    Brain <--> Mem
    Brain --> Actions
    Runner -- "TurnOutcome" --> Win
    Runner -- "TurnOutcome" --> TTS
    Runner -- "MovePlan / files" --> OrgUI
    TTS -- "started / finished" --> SM
```

---

## State Machine & Echo-Free Audio Handoff

```mermaid
stateDiagram-v2
    [*] --> SLEEPING
    SLEEPING --> WAKING : "wake() via 'Ana' / F9 / double-click / Space"
    WAKING --> LISTENING : "after waking_ms + chime + 150ms tail"
    WAKING --> SLEEPING : "sleep()"
    LISTENING --> WORKING : "heard_command(text)"
    LISTENING --> SLEEPING : "listening_ms (10s) or chat_listening_ms (25s) timeout / Esc"
    WORKING --> SPEAKING : "TTS started (keep_listening=true/false)"
    WORKING --> DONE : "no TTS & keep_listening=false"
    SPEAKING --> LISTENING : "TTS finished + 150ms tail (keep_listening=true)"
    SPEAKING --> DONE : "TTS finished + 150ms tail (keep_listening=false)"
    DONE --> SLEEPING : "after done_ms (1.8s)"
```

### Microphone & Speaker Rules
- **Single Input Stream:** `WakeWordListener` runs only in `SLEEPING` (when unmuted and no chime/TTS is playing). On `SLEEPING -> WAKING -> LISTENING`, `WakeWordListener.pause()` closes its PortAudio stream, and `VoiceListener` waits on `wake_word.wait_until_paused(0.5)` on its **worker thread** before opening `Recorder`'s stream.
- **Echo Guard:** During `WAKING` and `SPEAKING`, both `WakeWordListener` and `VoiceListener` stay paused. An `AUDIO_TAIL_MS = 150` quiet buffer runs after playback ends before reopening the mic.
- **Watchdogs:** `StateMachine` enforces `MAX_WAKING_HOLD_MS = 5000` and `MAX_SPEAKING_HOLD_MS = 25000` so stalled media playback can never wedge Ana out of `LISTENING` or `SLEEPING`.

---

## Directory & Module Map

| Path | Responsibility |
| :--- | :--- |
| `main.py` | Sets cwd to project root, configures `logs/ana.log`, handles `--autostart` / `--enable-autostart` / `--disable-autostart`, starts `ana.app.run()`. |
| `ana/app.py` | Wires `QLockFile` (`logs/ana.instance.lock`), `StateMachine`, `AnaWindow`, `CommandRunner`, `VoiceListener`, `WakeWordListener`, `HotkeyListener`, `SoundPlayer`, `VoiceResponder`, and `QSystemTrayIcon`. |
| `ana/core/config.py` | Deep-merges `config.json` over `DEFAULTS` into frozen dataclasses with type-safe fallbacks. |
| `ana/core/state.py` | Owns `State`, `ALLOWED_TRANSITIONS`, `StateMachine`, and timed transitions. |
| `ana/core/brain.py` | `AnaBrain`: Gemini JSON classification + Joi emotional persona + offline empathetic fallback. |
| `ana/core/memory.py` | `MemoryStore`: Thread-safe rolling conversation buffer + persisted user facts/moods (`logs/ana_memory.json`). |
| `ana/core/parser.py` | Deterministic English + Roman-Urdu keyword parser (`open_app`, `play_song`, `play_video`, `search_web`, `find_files`, `organize_files`, `undo_organize`, `sleep`). |
| `ana/core/runner.py` | `CommandRunner`: Runs `AnaBrain` and `run_action()` on a 2-thread `QThreadPool`. |
| `ana/ui/hologram.py` | `HologramRenderer`: 45 FPS `QPainter` canvas with crossfade, lean-forward scaling, scanlines, chromatic ghosting, and neon aura. |
| `ana/ui/window.py` | `AnaWindow`: Frameless translucent overlay + drag/double-click/Space/context menu + satellite sync. |
| `ana/ui/dialogue.py` | `DialoguePanel`: Glassmorphic scrollable dialogue card with live status header. |
| `ana/ui/organize_preview.py` | `OrganizePreviewWindow`: Preview/Apply/Undo/Cancel dialog for `organize_files`. |
| `ana/audio/voice_out.py` | `VoiceResponder`: Neural TTS (`gemini-2.5-flash-preview-tts` → `edge-tts` → Windows SAPI). |
| `ana/audio/sounds.py` | `SoundPlayer`: Preloads/synthesizes `holo_chime.wav` and optional custom cues in `assets/sounds/`. |
| `ana/actions/organize_files.py` | Safe top-level folder categorization, collision-free naming, `.lnk`/`.url` skipping, and `logs/organize_history.json` rollback. |

---

## Troubleshooting

- **Ana doesn't hear you / false triggers:** Run `.\.venv\Scripts\python.exe tools\mic_meter.py` and `.\.venv\Scripts\python.exe tests\list_microphones.py` to set `audio.input_device` and tune `audio.vad_floor` or `wake_word.sensitivity`.
- **Offline mode (no `GEMINI_API_KEY`):** Ana uses `ana/core/parser.py` + `EMOTIONAL_KEYWORDS` offline replies and Windows SAPI TTS automatically.
- **Inspecting runtime logs:** Check `logs/ana.log` for full state transitions, STT levels, brain routing, and stack traces.
