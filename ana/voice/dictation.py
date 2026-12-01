"""Real-time voice-to-text dictation mode ('Ana you write for me')."""

from __future__ import annotations

import logging
import time

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication

log = logging.getLogger(__name__)


def paste_text_to_focused_window(text: str) -> None:
    """Copy `text` to clipboard and send Ctrl+V so any focused app receives it cleanly."""
    clean = (text or "").strip()
    if not clean:
        return
    cb = QApplication.clipboard()
    if cb is not None:
        cb.setText(clean + " ")
    try:
        import keyboard

        time.sleep(0.05)
        keyboard.send("ctrl+v")
    except Exception as exc:  # noqa: BLE001
        log.debug("Could not send Ctrl+V during dictation: %s", exc)


class DictationController(QObject):
    """Manages continuous voice-to-text dictation into the active window."""

    state_changed = pyqtSignal(bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._active = False

    @property
    def active(self) -> bool:
        return self._active

    def start(self) -> None:
        if not self._active:
            self._active = True
            self.state_changed.emit(True)

    def stop(self) -> None:
        if self._active:
            self._active = False
            self.state_changed.emit(False)

    def handle_transcript(self, text: str, voice_listener) -> bool:
        """Process one dictated utterance. Returns True if dictation consumed it."""
        if not self._active:
            return False
        low = (text or "").strip().lower().strip(".!?")
        if low in {"stop writing", "stop typing", "stop dictation", "ana stop writing"}:
            self.stop()
            return False  # let caller announce stop
        paste_text_to_focused_window(text)
        if voice_listener is not None and voice_listener.enabled:
            QTimer.singleShot(150, voice_listener.start_capture)
        return True
