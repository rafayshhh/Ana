"""Global push-to-talk hotkey.

The `keyboard` package installs a system-wide hook and fires its callback on its
own thread, so the press is bounced onto the UI thread before `pressed` goes
out. If the hook cannot be installed, FEX logs it and carries on: double-click
and Space still wake him.
"""

from __future__ import annotations

import logging

from PyQt6.QtCore import QMetaObject, QObject, Qt, pyqtSignal, pyqtSlot

from ana.core.config import Config

log = logging.getLogger(__name__)


class HotkeyListener(QObject):
    """Emits `pressed` when the configured hotkey is hit anywhere in Windows."""

    pressed = pyqtSignal()

    def __init__(self, config: Config, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._hotkey = config.voice.hotkey
        self._handle = None

    @property
    def active(self) -> bool:
        return self._handle is not None

    def start(self) -> bool:
        if not self._hotkey or self._handle is not None:
            return self._handle is not None

        try:
            import keyboard

            self._handle = keyboard.add_hotkey(self._hotkey, self._on_press)
            log.info("Push-to-talk hotkey %s registered", self._hotkey.upper())
            return True
        except Exception:
            # Typically a permissions problem installing the low-level hook.
            log.exception(
                "Could not register the %s hotkey; use double-click or Space to wake FEX",
                self._hotkey.upper(),
            )
            self._handle = None
            return False

    def _on_press(self) -> None:
        """Called on a thread owned by the keyboard package, not by Qt.

        invokeMethod is the thread-safe way back into Qt from a foreign thread:
        it queues `_fire` onto the UI thread's event loop.
        """
        log.info("Hotkey %s pressed", self._hotkey.upper())
        QMetaObject.invokeMethod(self, "_fire", Qt.ConnectionType.QueuedConnection)

    @pyqtSlot()
    def _fire(self) -> None:
        self.pressed.emit()

    def stop(self) -> None:
        if self._handle is None:
            return
        try:
            import keyboard

            keyboard.remove_hotkey(self._handle)
            keyboard.unhook_all()  # drop the low-level hook too, so exit is clean
            log.info("Hotkey %s released", self._hotkey.upper())
        except Exception:
            log.exception("Could not remove the %s hotkey", self._hotkey)
        finally:
            self._handle = None
