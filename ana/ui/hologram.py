"""Real-time 45 FPS Blade Runner 2049 hologram renderer for Ana.

Draws alpha-keyed character poses with smooth crossfades, "You look lonely"
lean-forward scaling, neon radial aura, scrolling hologram scanlines, and
chromatic aberration glitch bursts on wake/speech transitions.
"""

from __future__ import annotations

import logging
import math
import random
from enum import Enum, auto

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QImage, QPainter, QPixmap, QRadialGradient
from PyQt6.QtWidgets import QWidget

from ana.core.config import Config
from ana.core.state import SPRITE_FOR_STATE, State

log = logging.getLogger(__name__)


class HologramMood(Enum):
    SLEEPING = auto()
    WAKING = auto()
    LISTENING = auto()
    LONELY_FIX = auto()
    SPEAKING = auto()
    WORKING = auto()
    HAPPY = auto()


POSE_NAMES = ("idle", "lonely_lean", "listening", "reaching", "warm_smile")

EMOTION_TO_POSE: dict[str, str] = {
    "lonely_fix": "reaching",
    "empathetic": "lonely_lean",
    "quiet_comfort": "lonely_lean",
    "guarded_deflection": "listening",
    "playful_tease": "warm_smile",
    "proud_warmth": "warm_smile",
    "warm": "warm_smile",
    "playful": "warm_smile",
    "attentive": "listening",
    "reflective": "lonely_lean",
}


class HologramRenderer(QWidget):
    """Animated cyberpunk hologram canvas inside AnaWindow."""

    def __init__(self, config: Config, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._config = config
        self._size = config.sprite_size
        self.setFixedSize(self._size, self._size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self._sprites: dict[str, QPixmap] = {}
        self._cyan_ghosts: dict[str, QPixmap] = {}
        self._magenta_ghosts: dict[str, QPixmap] = {}
        self._load_sprites()

        self._current_pose = "idle"
        self._prev_pose = "idle"
        self._fade = 1.0

        self._mood = HologramMood.SLEEPING
        self._speaking = False
        self._phase = 0.0
        self._scan_offset = 0.0
        self._scale = 0.94
        self._target_scale = 0.94
        self._opacity = config.hologram.idle_opacity
        self._target_opacity = config.hologram.idle_opacity
        self._glitch_ticks = 0

        interval = max(16, round(1000 / max(15, config.hologram.fps)))
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(interval)

    def _load_sprites(self) -> None:
        render_size = int(self._size * 0.88)
        for name in POSE_NAMES:
            path = self._config.hologram_path(name)
            pixmap = QPixmap(str(path))
            if pixmap.isNull():
                log.warning("Missing hologram sprite %s", path)
                continue
            scaled = pixmap.scaled(
                render_size,
                render_size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._sprites[name] = scaled
            self._cyan_ghosts[name] = _tint_alpha(scaled, QColor(94, 242, 255, 110))
            self._magenta_ghosts[name] = _tint_alpha(scaled, QColor(255, 79, 216, 110))

    def set_state(self, state: State) -> None:
        pose = SPRITE_FOR_STATE.get(state, "idle")
        if state is State.SLEEPING:
            self._mood = HologramMood.SLEEPING
            self._target_scale = 0.92
            self._target_opacity = self._config.hologram.idle_opacity
        elif state is State.WAKING:
            self._mood = HologramMood.WAKING
            self._target_scale = 1.08
            self._target_opacity = self._config.hologram.active_opacity
            self._trigger_glitch(14)
        elif state is State.LISTENING:
            self._mood = HologramMood.LISTENING
            self._target_scale = 1.02
            self._target_opacity = self._config.hologram.active_opacity
        elif state is State.WORKING:
            self._mood = HologramMood.WORKING
            self._target_scale = 1.04
            self._target_opacity = self._config.hologram.active_opacity
        elif state is State.SPEAKING:
            self._mood = HologramMood.SPEAKING
            self._target_scale = 1.06
            self._target_opacity = self._config.hologram.active_opacity
        elif state is State.DONE:
            self._mood = HologramMood.HAPPY
            self._target_scale = 1.02
            self._target_opacity = self._config.hologram.active_opacity

        self._switch_pose(pose)

    def set_emotion(self, emotion: str) -> None:
        pose = EMOTION_TO_POSE.get(emotion, "lonely_lean")
        if emotion == "lonely_fix":
            self._mood = HologramMood.LONELY_FIX
            self._target_scale = 1.12
            self._trigger_glitch(16)
        elif emotion in {"warm", "playful", "playful_tease", "proud_warmth"}:
            self._mood = HologramMood.HAPPY
            self._target_scale = 1.04
        elif emotion in {"quiet_comfort", "empathetic"}:
            self._mood = HologramMood.SPEAKING
            self._target_scale = 1.08
        self._switch_pose(pose)

    def set_speaking(self, speaking: bool) -> None:
        self._speaking = speaking
        if speaking:
            self._trigger_glitch(6)

    def _switch_pose(self, pose: str) -> None:
        if pose == self._current_pose:
            return
        self._prev_pose = self._current_pose
        self._current_pose = pose
        self._fade = 0.0

    def _trigger_glitch(self, ticks: int) -> None:
        if self._config.hologram.glitch_effects:
            self._glitch_ticks = max(self._glitch_ticks, ticks)

    def _tick(self) -> None:
        self._phase += 0.06
        self._scan_offset = (self._scan_offset + 0.8) % 6.0
        if self._fade < 1.0:
            self._fade = min(1.0, self._fade + 0.12)
        self._scale += (self._target_scale - self._scale) * 0.14
        self._opacity += (self._target_opacity - self._opacity) * 0.14
        if self._glitch_ticks > 0:
            self._glitch_ticks -= 1
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        w = float(self._size)
        h = float(self._size)
        bob_amp = 2.0 if self._mood is HologramMood.SLEEPING else 3.5
        bob_y = math.sin(self._phase) * bob_amp
        lean_y = -6.0 if self._mood in (HologramMood.WAKING, HologramMood.LONELY_FIX) else 0.0

        # Radial cyberpunk aura
        aura = QRadialGradient(QPointF(w / 2.0, h * 0.54), w * 0.48)
        if self._mood in (HologramMood.LONELY_FIX, HologramMood.WAKING, HologramMood.HAPPY):
            core_color = QColor(255, 79, 216, 90 if self._speaking else 65)
            rim_color = QColor(94, 242, 255, 30)
        elif self._mood is HologramMood.SLEEPING:
            core_color = QColor(115, 75, 220, 32)
            rim_color = QColor(94, 242, 255, 10)
        else:
            core_color = QColor(94, 242, 255, 80 if self._speaking else 55)
            rim_color = QColor(255, 79, 216, 28)
        aura.setColorAt(0.0, core_color)
        aura.setColorAt(0.65, rim_color)
        aura.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(QRectF(0.0, 0.0, w, h), aura)

        curr = self._sprites.get(self._current_pose)
        if curr is None:
            painter.setPen(QColor(94, 242, 255))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "ANA")
            return

        pulse = 1.0
        if self._speaking:
            pulse = 0.92 + 0.08 * math.sin(self._phase * 3.8)
        effective_alpha = max(0.2, min(1.0, self._opacity * pulse))

        dx = (w - curr.width() * self._scale) / 2.0
        dy = (h - curr.height() * self._scale) / 2.0 + bob_y + lean_y
        target_rect = QRectF(dx, dy, curr.width() * self._scale, curr.height() * self._scale)

        # Chromatic aberration ghosting during wake/glitch
        if self._glitch_ticks > 0:
            jitter = random.uniform(2.5, 6.5)
            cyan = self._cyan_ghosts.get(self._current_pose)
            magenta = self._magenta_ghosts.get(self._current_pose)
            if cyan is not None:
                painter.setOpacity(effective_alpha * 0.45)
                painter.drawPixmap(target_rect.translated(-jitter, 0), cyan, QRectF(cyan.rect()))
            if magenta is not None:
                painter.setOpacity(effective_alpha * 0.45)
                painter.drawPixmap(target_rect.translated(jitter, 0), magenta, QRectF(magenta.rect()))

        # Crossfade previous pose -> current pose
        prev = self._sprites.get(self._prev_pose)
        if self._fade < 1.0 and prev is not None:
            painter.setOpacity(effective_alpha * (1.0 - self._fade))
            painter.drawPixmap(target_rect, prev, QRectF(prev.rect()))

        painter.setOpacity(effective_alpha * self._fade)
        painter.drawPixmap(target_rect, curr, QRectF(curr.rect()))

        # Subtle hologram scanlines
        if self._config.hologram.scanlines:
            painter.setOpacity(0.16 if self._mood is HologramMood.SLEEPING else 0.11)
            painter.setPen(QColor(15, 10, 30, 180))
            y = self._scan_offset
            while y < h:
                painter.drawLine(QPointF(0.0, y), QPointF(w, y))
                y += 4.0


def _tint_alpha(pixmap: QPixmap, color: QColor) -> QPixmap:
    tinted = QPixmap(pixmap.size())
    tinted.fill(Qt.GlobalColor.transparent)
    p = QPainter(tinted)
    p.drawPixmap(0, 0, pixmap)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(tinted.rect(), color)
    p.end()
    return tinted


def make_fallback_pixmap(size: int = 128) -> QPixmap:
    """Minimal fallback badge if sprite files are absent."""
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    return QPixmap.fromImage(img)
