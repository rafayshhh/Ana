"""The Ana hologram window: frameless, transparent, always-on-top, draggable.

Owns the HologramRenderer canvas and satellite windows (SpeechBubble,
DialoguePanel, CommandInput).
"""

from __future__ import annotations

import logging

from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QMenu, QWidget

from ana.core.autostart import disable as disable_autostart
from ana.core.autostart import enable as enable_autostart
from ana.core.autostart import is_enabled as autostart_enabled
from ana.core.config import Config
from ana.core.state import State
from ana.ui.bubble import SpeechBubble
from ana.ui.command_input import CommandInput
from ana.ui.dialogue import DialoguePanel
from ana.ui.hologram import HologramRenderer
from ana.ui.mic_badge import MicOffBadge

log = logging.getLogger(__name__)


class AnaWindow(QWidget):
    """Renders Ana's hologram and turns user input into wake/command signals."""

    wake_requested = pyqtSignal()
    command_entered = pyqtSignal(str)
    sleep_requested = pyqtSignal()
    typing = pyqtSignal()
    clear_memory_requested = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(self, config: Config) -> None:
        super().__init__()
        self._config = config
        self._drag_offset: QPoint | None = None
        self._user_moved = False

        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if config.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Ana")
        self.setFixedSize(config.sprite_size, config.sprite_size)

        self._hologram = HologramRenderer(config, self)
        self._hologram.setGeometry(0, 0, config.sprite_size, config.sprite_size)

        self._badge = MicOffBadge(self)
        self._badge.move(config.sprite_size - self._badge.width() - 4, 4)

        self._bubble = SpeechBubble()
        self._dialogue = DialoguePanel(
            width=config.ui.dialogue_width,
            max_height=config.ui.dialogue_max_height,
        )
        self._dialogue.sleep_clicked.connect(self.sleep_requested.emit)

        self._input = CommandInput(
            config.ui.input_width,
            placeholder="talk to Ana, Esc to rest",
        )
        self._input.submitted.connect(self.command_entered.emit)
        self._input.dismissed.connect(self.sleep_requested.emit)
        self._input.typing.connect(self.typing.emit)

        self._place_window()
        self.show_state(State.SLEEPING)

    def show_state(self, state: State) -> None:
        self._hologram.set_state(state)
        self.setToolTip(f"Ana: {state.name.lower()}")

        if state is State.LISTENING:
            self._sync_satellites()
            self._input.open()
            if self._dialogue.isVisible():
                self._dialogue.set_status("listening")
        else:
            self._input.close_input()
            if state is State.WORKING and self._dialogue.isVisible():
                self._dialogue.set_status("...")
            elif state is State.SPEAKING and self._dialogue.isVisible():
                self._dialogue.set_status("with you")
            elif state is State.SLEEPING:
                self._hologram.set_speaking(False)
                self._dialogue.hide()

    def show_emotion(self, emotion: str) -> None:
        self._hologram.set_emotion(emotion)

    def set_speaking(self, speaking: bool) -> None:
        self._hologram.set_speaking(speaking)

    def set_muted(self, muted: bool) -> None:
        """Show or hide the mic-off badge in Ana's corner."""
        self._badge.setVisible(muted)
        self._badge.raise_()

    def say(self, text: str, duration_ms: int | None = None) -> None:
        """Show a short status message in the floating bubble above Ana."""
        self._sync_satellites()
        self._bubble.say(text, self._config.ui.bubble_ms if duration_ms is None else duration_ms)

    def show_dialogue(
        self,
        text: str,
        *,
        status: str = "PRESENT",
        duration_ms: int | None = None,
    ) -> None:
        """Display Ana's emotional reply in the cyberpunk dialogue panel."""
        self._sync_satellites()
        self._dialogue.show_message(text, status=status, duration_ms=duration_ms)

    def _place_window(self) -> None:
        if self._config.start_position is not None:
            self.move(*self._config.start_position)
            return
        screen = self.screen()
        if screen is None:
            return
        area = screen.availableGeometry()
        margin = 24
        self.move(
            area.right() - self.width() - margin,
            area.bottom() - self.height() - margin,
        )

    def _sync_satellites(self) -> None:
        frame = self.frameGeometry()
        self._bubble.set_anchor(QPoint(frame.center().x(), frame.top()))
        self._dialogue.set_anchor(frame)
        self._input.set_anchor(frame)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._config.start_position is None and not self._user_moved:
            self._place_window()
        self._sync_satellites()

    def moveEvent(self, event) -> None:
        super().moveEvent(event)
        self._sync_satellites()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._bubble.hide()
        self._dialogue.hide()
        self._input.close_input()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self._user_moved = True
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.wake_requested.emit()
            event.accept()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Space:
            self.wake_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        menu.addAction(f'Wake Ana (say "{self._config.assistant_name}")', self.wake_requested.emit)
        menu.addAction("Clear Memory", self.clear_memory_requested.emit)
        start_with_windows = menu.addAction("Start with Windows")
        start_with_windows.setCheckable(True)
        start_with_windows.setChecked(autostart_enabled())
        start_with_windows.toggled.connect(self._set_autostart)
        menu.addSeparator()
        menu.addAction("Quit", self.quit_requested.emit)
        menu.exec(event.globalPos())

    def _set_autostart(self, enabled: bool) -> None:
        try:
            if enabled:
                enable_autostart()
            else:
                disable_autostart()
        except OSError:
            log.exception("Could not change Start with Windows")


# Compatibility alias
FexWindow = AnaWindow
