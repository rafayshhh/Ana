# Hologram & Desktop UI

Ana's interface is a frameless, always-on-top, click-through-friendly PyQt6 desktop overlay (`ana/ui/`) centered around an animated holographic companion portrait and a translucent floating dialogue panel.

---

## 1. Window Architecture (`ana/ui/window.py`)

- **`AnaWindow`**: Frameless transparent `QWidget` (`Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool`).
- Positioned in the bottom-right corner of the primary screen (configurable via `ui.margin_right` and `ui.margin_bottom`).
- **System tray integration**: Provides quick access to show/hide, open command input, toggle listening, or quit cleanly.
- **Thread safety**: All background workers (wake word, STT, TTS, action runner) communicate with `AnaWindow` exclusively through Qt signals/slots; UI widgets are never touched from worker threads.

---

## 2. Hologram Portrait (`ana/ui/hologram.py`)

- **`HologramWidget`**: Renders Ana's layered holographic portrait using `QPainter` with:
  - **Emotion-driven portrait selection**: Switches portrait assets from `assets/portraits/` based on current `State` and `emotion` (e.g., idle, listening, speaking, warm smile, reaching, lonely lean).
  - **Animated holographic effects**: Subtle breathing/floating motion, scanlines, cyan/teal rim glow, and audio-reactive pulse intensity while speaking or listening.
  - **Graceful fallback**: Renders a stylized procedural hologram ring if a portrait image is missing.

---

## 3. Floating Dialogue Panel (`ana/ui/dialogue.py` & `ana/ui/bubble.py`)

- **`DialoguePanel`**: Scrollable translucent message container anchored beside/above the hologram.
  - Uses a transparent `QScrollArea` viewport (`setAutoFillBackground(False)` and `background: transparent;`) so chat bubbles float cleanly over the desktop without an opaque gray box.
  - Dynamically resizes to fit content up to a maximum height, keeping the latest message scrolled into view.
- **`ChatBubble`**: Styled message cards distinguishing user utterances from Ana's replies, with theme colors from `ana/ui/theme.py`.

---

## 4. Input, Status & Action Overlays

- **`CommandInput` (`ana/ui/command_input.py`)**: Compact floating text input bar for typing commands or chatting silently without a microphone.
- **`MicBadge` (`ana/ui/mic_badge.py`)**: Visual indicator reflecting `State.IDLE`, `State.LISTENING`, `State.THINKING`, and `State.SPEAKING`.
- **`ResultsPopup` (`ana/ui/results.py`)**: Displays structured file search results from `find_files` with click-to-open support.
- **`OrganizePreviewDialog` (`ana/ui/organize_preview.py`)**: Interactive confirmation modal showing proposed file moves before `organize_files` executes anything on disk.

---

## 5. Theme System (`ana/ui/theme.py`)

Centralizes colors, typography, radii, and opacity constants for the cyan/obsidian Blade Runner-inspired holographic aesthetic.
