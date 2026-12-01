"""Real-time 45-60 FPS Blade Runner 2049 hologram renderer for Ana.

Renders edge-decontaminated, DPR-aware character poses with bottom-up
materialize/dematerialize transitions, emitter projection cone, volumetric dust
particles, cursor-tracked parallax, audio-driven lip sync, and alpha-blended
chromatic glitch bursts — without opaque black/white line artifacts.
"""

from __future__ import annotations

import logging
import math
import random
import time
from enum import Enum, auto

import numpy as np
from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import QWidget

from ana.core.config import Config
from ana.core.state import State, load_pose_mappings

log = logging.getLogger(__name__)


class HologramMood(Enum):
    SLEEPING = auto()
    WAKING = auto()
    LISTENING = auto()
    LONELY_FIX = auto()
    SPEAKING = auto()
    WORKING = auto()
    HAPPY = auto()


MOUTH_POSE_MAP: dict[str, str] = {
    "closed": "speaking_closed",
    "small": "speaking_small",
    "wide": "speaking_wide",
    "o": "speaking_o",
}


class _Particle:
    __slots__ = ("alpha", "is_mote", "phase", "r", "vx", "vy", "x", "y")

    def __init__(self, rng: random.Random) -> None:
        self.reset(rng, initial=True)

    def reset(self, rng: random.Random, initial: bool = False) -> None:
        self.x = rng.uniform(0.18, 0.82)
        self.y = rng.uniform(0.12, 0.96) if initial else rng.uniform(0.86, 0.98)
        self.vx = rng.uniform(-0.0025, 0.0025)
        self.vy = -rng.uniform(0.003, 0.009)
        self.r = rng.uniform(1.0, 2.4)
        self.alpha = rng.uniform(0.18, 0.55)
        self.phase = rng.uniform(0.0, math.pi * 2.0)
        self.is_mote = rng.random() < 0.35


def decontaminate_qimage(image: QImage) -> QImage:
    """Un-premultiply, clean outer 1px fringe, and bleed interior RGB into alpha=0."""
    img = image.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = img.width(), img.height()
    if w <= 0 or h <= 0:
        return img
    ptr = img.bits()
    if ptr is None:
        return img
    ptr.setsize(img.sizeInBytes())
    arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4)).copy()

    alpha = arr[..., 3].astype(np.float32)
    rgb = arr[..., :3].astype(np.float32)

    # Un-premultiply semi-transparent pixels
    nz = alpha > 0
    factor = np.where(nz, 255.0 / np.maximum(alpha, 1.0), 1.0)
    rgb_clean = np.clip(rgb * factor[..., None], 0.0, 255.0)

    # Suppress very faint (<16) edge dust that often carries matte tint
    alpha = np.where(alpha < 16.0, 0.0, alpha)

    # 1px interior color bleed into transparent pixels (fast 4-neighbor passes)
    solid = alpha >= 160.0
    bled = rgb_clean.copy()
    has_color = solid.copy()
    for _ in range(3):
        if np.all(has_color):
            break
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sy0 = max(0, -dy)
            sy1 = h - max(0, dy)
            sx0 = max(0, -dx)
            sx1 = w - max(0, dx)
            ty0 = max(0, dy)
            ty1 = h - max(0, -dy)
            tx0 = max(0, dx)
            tx1 = w - max(0, -dx)
            need = ~has_color[ty0:ty1, tx0:tx1] & has_color[sy0:sy1, sx0:sx1]
            if np.any(need):
                bled[ty0:ty1, tx0:tx1][need] = bled[sy0:sy1, sx0:sx1][need]
                has_color[ty0:ty1, tx0:tx1][need] = True

    out = np.dstack([
        np.clip(np.where(solid[..., None], rgb_clean, bled), 0, 255).astype(np.uint8),
        np.clip(alpha, 0, 255).astype(np.uint8),
    ])
    res = QImage(out.data, w, h, w * 4, QImage.Format.Format_RGBA8888).copy()
    return res


def _tint_alpha(pixmap: QPixmap, color: QColor) -> QPixmap:
    tinted = QPixmap(pixmap.size())
    tinted.setDevicePixelRatio(pixmap.devicePixelRatio())
    tinted.fill(Qt.GlobalColor.transparent)
    p = QPainter(tinted)
    p.drawPixmap(0, 0, pixmap)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(QRectF(0, 0, pixmap.width() / pixmap.devicePixelRatio(), pixmap.height() / pixmap.devicePixelRatio()), color)
    p.end()
    return tinted


def make_fallback_pixmap(size: int = 128) -> QPixmap:
    """Minimal fallback badge if sprite files are absent."""
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    return QPixmap.fromImage(img)


class HologramRenderer(QWidget):
    """Animated cyberpunk hologram canvas inside AnaWindow."""

    def __init__(self, config: Config, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._config = config
        self._size = config.sprite_size
        self.setFixedSize(self._size, self._size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self._pose_names, self._state_to_pose, self._emotion_to_pose = load_pose_mappings(config.hologram_dir)
        self._sprites: dict[str, QPixmap] = {}
        self._cyan_ghosts: dict[str, QPixmap] = {}
        self._magenta_ghosts: dict[str, QPixmap] = {}
        self._red_ghosts: dict[str, QPixmap] = {}
        self._aura_cache: dict[str, QPixmap] = {}
        self._cone_pixmap: QPixmap | None = None
        self._shimmer_tile: QPixmap | None = None
        self._dpr = 1.0

        self._load_sprites()
        self._build_static_layers()

        self._current_pose = "idle"
        self._prev_pose = "idle"
        self._fade = 1.0

        self._mouth_shape = "closed"
        self._mouth_pose = "speaking_closed"
        self._prev_mouth_pose = "speaking_closed"
        self._mouth_fade = 1.0

        self._mood = HologramMood.SLEEPING
        self._speaking = False
        self._speech_level = 0.0
        self._smooth_speech = 0.0
        self._hovered = False
        self._dragging = False
        self._error_glitch_ticks = 0
        self._click_pulse = 0.0
        self._success_pulse = 0.0

        self._cursor_target_x = 0.0
        self._cursor_target_y = 0.0
        self._cursor_x = 0.0
        self._cursor_y = 0.0

        self._rng = random.Random()
        self._particles = [_Particle(self._rng) for _ in range(18)]

        self._phase = 0.0
        self._finger_phase = 0.0
        self._scan_offset = 0.0
        self._scale = 0.94
        self._target_scale = 0.94
        self._opacity = config.hologram.idle_opacity
        self._target_opacity = config.hologram.idle_opacity
        self._materialize = 1.0
        self._materialize_dir = 0  # +1 waking, -1 sleeping, 0 steady
        self._glitch_ticks = 0
        self._dropout_ticks = 0
        self._flicker_mul = 1.0
        self._blink_timer = 0.0
        self._next_blink_at = self._rng.uniform(2.2, 5.8)
        self._idle_seconds = 0.0
        self._glance_x = 0.0
        self._next_glance_at = self._rng.uniform(4.0, 9.0)

        # Adaptive quality tracking
        self._effective_quality = config.hologram.quality if config.hologram.quality in {"high", "low"} else "high"
        self._over_budget_s = 0.0
        self._under_budget_s = 0.0
        self._last_tick_ts = time.perf_counter()

        fps = max(15, min(60, config.hologram.fps))
        self._frame_budget_s = 1.0 / float(fps)
        interval = max(16, round(1000 / fps))
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(interval)

    def set_display_size(self, size: int) -> None:
        size = max(96, int(size))
        if size == self._size:
            return
        self._size = size
        self.setFixedSize(size, size)
        self._sprites.clear()
        self._cyan_ghosts.clear()
        self._magenta_ghosts.clear()
        self._red_ghosts.clear()
        self._load_sprites()
        self._build_static_layers()
        self.update()

    def _current_dpr(self) -> float:
        try:
            dpr = float(self.devicePixelRatioF())
            return max(1.0, min(3.0, dpr))
        except Exception:  # noqa: BLE001
            return 1.0

    def _load_sprites(self) -> None:
        self._dpr = self._current_dpr()
        render_size = max(64, round(self._size * 0.88 * self._dpr))
        for name in self._pose_names:
            path = self._config.hologram_path(name)
            img = QImage(str(path))
            if img.isNull():
                log.warning("Missing hologram sprite %s", path)
                continue
            cleaned = decontaminate_qimage(img)
            pixmap = QPixmap.fromImage(cleaned).scaled(
                render_size,
                render_size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            pixmap.setDevicePixelRatio(self._dpr)
            self._sprites[name] = pixmap
            self._cyan_ghosts[name] = _tint_alpha(pixmap, QColor(94, 242, 255, 95))
            self._magenta_ghosts[name] = _tint_alpha(pixmap, QColor(255, 79, 216, 95))
            self._red_ghosts[name] = _tint_alpha(pixmap, QColor(255, 59, 92, 115))

    def _build_static_layers(self) -> None:
        s = self._size
        self._aura_cache.clear()
        specs = {
            "cyan": (QColor(94, 242, 255, 72), QColor(255, 79, 216, 26)),
            "magenta": (QColor(255, 79, 216, 78), QColor(94, 242, 255, 28)),
            "sleeping": (QColor(115, 75, 220, 30), QColor(94, 242, 255, 10)),
            "error": (QColor(255, 59, 92, 85), QColor(255, 79, 216, 30)),
        }
        for key, (core, rim) in specs.items():
            pm = QPixmap(s, s)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            grad = QRadialGradient(QPointF(s / 2.0, s * 0.54), s * 0.48)
            grad.setColorAt(0.0, core)
            grad.setColorAt(0.65, rim)
            grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.fillRect(QRectF(0.0, 0.0, float(s), float(s)), grad)
            p.end()
            self._aura_cache[key] = pm

        # Soft bottom-up emitter cone
        cone = QPixmap(s, s)
        cone.fill(Qt.GlobalColor.transparent)
        cp = QPainter(cone)
        cp.setRenderHint(QPainter.RenderHint.Antialiasing)
        cone_grad = QLinearGradient(QPointF(s / 2.0, float(s)), QPointF(s / 2.0, s * 0.35))
        cone_grad.setColorAt(0.0, QColor(94, 242, 255, 42))
        cone_grad.setColorAt(0.45, QColor(255, 79, 216, 16))
        cone_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        cp.setPen(Qt.PenStyle.NoPen)
        cp.setBrush(cone_grad)
        cp.drawPolygon([
            QPointF(s * 0.34, float(s)),
            QPointF(s * 0.66, float(s)),
            QPointF(s * 0.86, s * 0.35),
            QPointF(s * 0.14, s * 0.35),
        ])
        cp.end()
        self._cone_pixmap = cone

        # Subtle alpha-only shimmer tile (max 6% alpha, soft gradient, no hard 1px lines)
        tile_h = 16
        tile = QPixmap(s, tile_h)
        tile.fill(Qt.GlobalColor.transparent)
        tp = QPainter(tile)
        shimmer_grad = QLinearGradient(0.0, 0.0, 0.0, float(tile_h))
        shimmer_grad.setColorAt(0.0, QColor(94, 242, 255, 0))
        shimmer_grad.setColorAt(0.5, QColor(94, 242, 255, 14))  # ~5.5% alpha
        shimmer_grad.setColorAt(1.0, QColor(94, 242, 255, 0))
        tp.fillRect(0, 0, s, tile_h, shimmer_grad)
        tp.end()
        self._shimmer_tile = tile

    def set_state(self, state: State) -> None:
        pose = self._state_to_pose.get(state, "idle")
        self._idle_seconds = 0.0
        if state is State.SLEEPING:
            if self._mood is not HologramMood.SLEEPING:
                self._materialize_dir = -1
                self._materialize = 1.0
            self._mood = HologramMood.SLEEPING
            self._target_scale = 0.92
            self._target_opacity = self._config.hologram.idle_opacity
            self.set_speaking(False)
        elif state is State.WAKING:
            self._mood = HologramMood.WAKING
            self._target_scale = 1.08
            self._target_opacity = self._config.hologram.active_opacity
            self._materialize_dir = 1
            self._materialize = 0.0
            self._trigger_glitch(10)
        elif state is State.LISTENING:
            self._mood = HologramMood.LISTENING
            self._target_scale = 1.02
            self._target_opacity = self._config.hologram.active_opacity
            self.set_speaking(False)
        elif state is State.WORKING:
            self._mood = HologramMood.WORKING
            self._target_scale = 1.04
            self._target_opacity = self._config.hologram.active_opacity
            self.set_speaking(False)
        elif state is State.SPEAKING:
            self._mood = HologramMood.SPEAKING
            self._target_scale = 1.06
            self._target_opacity = self._config.hologram.active_opacity
        elif state is State.DONE:
            self._mood = HologramMood.HAPPY
            self._target_scale = 1.02
            self._target_opacity = self._config.hologram.active_opacity
            self._success_pulse = 1.0
            self.set_speaking(False)

        self._switch_pose(pose)

    def set_emotion(self, emotion: str) -> None:
        pose = self._emotion_to_pose.get(emotion, "lonely_lean")
        self._idle_seconds = 0.0
        if emotion == "lonely_fix":
            self._mood = HologramMood.LONELY_FIX
            self._target_scale = 1.12
            self._trigger_glitch(12)
        elif emotion in {"warm", "playful", "playful_tease", "proud_warmth"}:
            self._mood = HologramMood.HAPPY
            self._target_scale = 1.04
            self._success_pulse = 0.8
        elif emotion in {"quiet_comfort", "empathetic"}:
            self._mood = HologramMood.SPEAKING
            self._target_scale = 1.08
        elif emotion == "error":
            self.trigger_error_glitch()
        self._switch_pose(pose)

    def set_speaking(self, speaking: bool) -> None:
        self._speaking = speaking
        if speaking:
            self._trigger_glitch(5)
        else:
            self._speech_level = 0.0
            self._smooth_speech = 0.0
            self._mouth_shape = "closed"
            self._prev_mouth_pose = self._mouth_pose
            self._mouth_pose = "speaking_closed"
            self._mouth_fade = 1.0

    def set_speech_level(self, level: float) -> None:
        """Update real-time normalized speech amplitude (0.0-1.0) from TTS audio."""
        self.set_speech_frame(level, self._mouth_shape_from_level(level))

    def set_speech_frame(self, level: float, mouth_shape: str = "closed") -> None:
        """Update speech amplitude (0.0-1.0) and target mouth shape."""
        self._speech_level = max(0.0, min(1.0, float(level)))
        shape = mouth_shape if mouth_shape in MOUTH_POSE_MAP else "closed"
        if shape != self._mouth_shape:
            self._mouth_shape = shape
            target_pose = MOUTH_POSE_MAP[shape]
            if target_pose != self._mouth_pose and target_pose in self._sprites:
                self._prev_mouth_pose = self._mouth_pose
                self._mouth_pose = target_pose
                self._mouth_fade = 0.0

    @staticmethod
    def _mouth_shape_from_level(level: float) -> str:
        if level < 0.08:
            return "closed"
        if level < 0.35:
            return "small"
        if level < 0.68:
            return "o"
        return "wide"

    def set_hovered(self, hovered: bool) -> None:
        """Brighten aura and lean slightly forward when the user hovers over Ana."""
        self._hovered = hovered
        if hovered and self._mood is HologramMood.SLEEPING:
            self._target_opacity = min(0.95, self._config.hologram.idle_opacity + 0.18)
        elif not hovered and self._mood is HologramMood.SLEEPING:
            self._target_opacity = self._config.hologram.idle_opacity

    def set_dragging(self, dragging: bool) -> None:
        """Trigger light glitching while the user drags the hologram window."""
        self._dragging = dragging
        if dragging:
            self._trigger_glitch(6)

    def set_cursor_offset(self, nx: float, ny: float) -> None:
        """Set normalized cursor offset (-1.0..1.0) for smooth parallax tracking."""
        if not self._config.hologram.cursor_tracking:
            self._cursor_target_x = 0.0
            self._cursor_target_y = 0.0
            return
        self._cursor_target_x = max(-1.0, min(1.0, float(nx)))
        self._cursor_target_y = max(-1.0, min(1.0, float(ny)))

    def trigger_click_reaction(self) -> None:
        """Brief acknowledging pulse when the user clicks Ana."""
        self._click_pulse = 1.0
        self._trigger_glitch(4)

    def trigger_error_glitch(self) -> None:
        """Brief red-tinted glitch burst on command/system errors."""
        self._error_glitch_ticks = 10
        self._trigger_glitch(8)

    def trigger_joi_gesture(self) -> None:
        """Switch to Joi's iconic leaning/pointing finger gesture with glitch burst."""
        self._mood = HologramMood.LONELY_FIX
        self._target_scale = 1.12
        self._target_opacity = self._config.hologram.active_opacity
        self._finger_phase = 0.0
        self._trigger_glitch(12)
        self._switch_pose("reaching")

    def _switch_pose(self, pose: str) -> None:
        if pose not in self._sprites and "idle" in self._sprites:
            pose = "idle"
        if pose == self._current_pose:
            return
        self._prev_pose = self._current_pose
        self._current_pose = pose
        self._fade = 0.0

    def _trigger_glitch(self, ticks: int) -> None:
        if self._config.hologram.glitch_effects and self._config.hologram.glitch_intensity > 0.0:
            scaled = max(1, round(ticks * (0.4 + 0.8 * self._config.hologram.glitch_intensity)))
            self._glitch_ticks = max(self._glitch_ticks, scaled)

    def _tick(self) -> None:
        now = time.perf_counter()
        dt = max(0.005, min(0.1, now - self._last_tick_ts))
        self._last_tick_ts = now

        # Adaptive quality monitoring
        if self._config.hologram.quality == "auto":
            if dt > self._frame_budget_s * 1.25:
                self._over_budget_s += dt
                self._under_budget_s = 0.0
                if self._over_budget_s >= 1.0:
                    self._effective_quality = "low"
            else:
                self._under_budget_s += dt
                self._over_budget_s = max(0.0, self._over_budget_s - dt * 0.5)
                if self._under_budget_s >= 2.0:
                    self._effective_quality = "high"

        self._phase += dt * 2.6
        self._finger_phase = (self._finger_phase + dt * 2.0) % (math.pi * 2.0)
        self._scan_offset = (self._scan_offset + dt * 28.0) % 16.0

        if self._fade < 1.0:
            self._fade = min(1.0, self._fade + dt * 6.5)

        # 50 ms lip-sync crossfade
        if self._mouth_fade < 1.0:
            self._mouth_fade = min(1.0, self._mouth_fade + dt / 0.05)

        # Materialize / dematerialize progress (400-700 ms)
        mat_s = max(0.25, self._config.hologram.materialize_ms / 1000.0)
        if self._materialize_dir > 0:
            self._materialize = min(1.0, self._materialize + dt / mat_s)
            if self._materialize >= 1.0:
                self._materialize_dir = 0
        elif self._materialize_dir < 0:
            self._materialize = max(0.25, self._materialize - dt / mat_s)
            if self._materialize <= 0.25:
                self._materialize_dir = 0
        else:
            self._materialize = 1.0

        # Cursor parallax easing
        self._cursor_x += (self._cursor_target_x - self._cursor_x) * 0.12
        self._cursor_y += (self._cursor_target_y - self._cursor_y) * 0.12

        # Idle longevity -> lonely_lean
        if self._mood is HologramMood.SLEEPING:
            self._idle_seconds += dt
            if self._idle_seconds > 45.0 and self._current_pose == "idle" and "lonely_lean" in self._sprites:
                self._switch_pose("lonely_lean")
            self._next_glance_at -= dt
            if self._next_glance_at <= 0.0:
                self._glance_x = self._rng.uniform(-2.5, 2.5)
                self._next_glance_at = self._rng.uniform(4.0, 9.0)
            if self._rng.random() < 0.004 * self._config.hologram.glitch_intensity:
                self._trigger_glitch(4)
        else:
            self._glance_x *= 0.9

        desired_scale = self._target_scale + (0.04 if self._hovered else 0.0) + (0.025 * self._click_pulse)
        if self._speaking:
            target_level = (
                self._speech_level
                if self._speech_level > 0.01
                else (0.32 + 0.22 * math.sin(self._phase * 4.2))
            )
            self._smooth_speech += (target_level - self._smooth_speech) * 0.45
            desired_scale += 0.025 * self._smooth_speech
        else:
            self._smooth_speech *= 0.65

        self._scale += (desired_scale - self._scale) * 0.15
        self._opacity += (self._target_opacity - self._opacity) * 0.15
        self._click_pulse = max(0.0, self._click_pulse - dt * 2.8)
        self._success_pulse = max(0.0, self._success_pulse - dt * 1.4)

        # Natural blink every 2-6 seconds
        self._blink_timer += dt
        if self._blink_timer >= self._next_blink_at + 0.13:
            self._blink_timer = 0.0
            self._next_blink_at = self._rng.uniform(2.0, 6.0)

        # Flicker & occasional 1-3 frame soft dropout
        flick_amt = self._config.hologram.flicker_amount
        if flick_amt > 0.0:
            self._flicker_mul = 1.0 - self._rng.uniform(0.0, flick_amt)
            if self._dropout_ticks == 0 and self._rng.random() < 0.003:
                self._dropout_ticks = self._rng.randint(1, 2)
        else:
            self._flicker_mul = 1.0

        if self._dropout_ticks > 0:
            self._dropout_ticks -= 1
        if self._glitch_ticks > 0:
            self._glitch_ticks -= 1
        elif self._dragging and self._rng.random() < 0.25:
            self._trigger_glitch(3)
        if self._error_glitch_ticks > 0:
            self._error_glitch_ticks -= 1

        # Update pre-allocated particle pool
        if self._config.hologram.particles and self._effective_quality != "low":
            speed_mul = 1.6 if self._mood is HologramMood.WORKING else 1.0
            for pt in self._particles:
                pt.x += pt.vx * speed_mul
                pt.y += pt.vy * speed_mul
                pt.phase += dt * 2.0
                if pt.y < 0.08 or pt.x < 0.05 or pt.x > 0.95:
                    pt.reset(self._rng, initial=False)

        self.update()

    def _active_sprite_for_render(self) -> tuple[QPixmap | None, QPixmap | None, float]:
        """Return (primary_sprite, crossfade_prev_sprite, crossfade_alpha)."""
        if self._speaking and self._config.hologram.lip_sync and self._mouth_pose in self._sprites:
            curr = self._sprites[self._mouth_pose]
            prev = self._sprites.get(self._prev_mouth_pose)
            return curr, prev, self._mouth_fade
        curr = self._sprites.get(self._current_pose)
        prev = self._sprites.get(self._prev_pose)
        return curr, prev, self._fade

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        # Clear backing store cleanly so no stale translucent pixels accumulate
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        w = float(self._size)
        h = float(self._size)
        bob_amp = 2.0 if self._mood is HologramMood.SLEEPING else 3.5
        bob_y = math.sin(self._phase) * bob_amp
        lean_y = -5.0 if self._mood in (HologramMood.WAKING, HologramMood.LONELY_FIX) else 0.0
        is_reaching = self._current_pose == "reaching" or self._mood is HologramMood.LONELY_FIX
        reach_x = math.sin(self._phase * 2.1) * 2.2 if is_reaching else 0.0

        # 1. Pre-rendered radial aura + audio-reactive pulse
        if self._error_glitch_ticks > 0:
            aura_key = "error"
        elif self._mood in (HologramMood.LONELY_FIX, HologramMood.WAKING, HologramMood.HAPPY):
            aura_key = "magenta"
        elif self._mood is HologramMood.SLEEPING:
            aura_key = "sleeping"
        else:
            aura_key = "cyan"
        aura_pm = self._aura_cache.get(aura_key)
        if aura_pm is not None:
            aura_alpha = 0.78 + (0.22 * self._smooth_speech if self._speaking else 0.0) + 0.2 * self._success_pulse
            painter.setOpacity(max(0.2, min(1.0, aura_alpha * self._flicker_mul)))
            painter.drawPixmap(0, 0, aura_pm)

        # 2. Soft emitter projection cone from below
        if self._cone_pixmap is not None:
            painter.setOpacity((0.45 if self._mood is HologramMood.SLEEPING else 0.72) * self._flicker_mul)
            painter.drawPixmap(0, 0, self._cone_pixmap)

        curr, prev, fade = self._active_sprite_for_render()
        if curr is None:
            painter.setOpacity(1.0)
            painter.setPen(QColor(94, 242, 255))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "ANA")
            return

        pulse = (0.94 + 0.06 * self._smooth_speech) if self._speaking else 1.0
        dropout_mul = 0.68 if self._dropout_ticks > 0 else 1.0
        effective_alpha = max(0.18, min(1.0, self._opacity * pulse * self._flicker_mul * dropout_mul))

        # Micro-motion + cursor parallax (integer pixel snapped)
        speak_nod_y = -2.0 * self._smooth_speech if self._speaking else 0.0
        speak_tilt_x = math.sin(self._phase * 2.7) * 1.4 * self._smooth_speech if self._speaking else 0.0
        parallax_x = self._cursor_x * 4.5 + self._glance_x
        parallax_y = self._cursor_y * 2.5

        logical_w = curr.width() / self._dpr
        logical_h = curr.height() / self._dpr
        tw = max(1, round(logical_w * self._scale))
        th = max(1, round(logical_h * self._scale))
        dx = round((w - tw) / 2.0 + reach_x + speak_tilt_x + parallax_x)
        dy = round((h - th) / 2.0 + bob_y + lean_y + speak_nod_y + parallax_y)
        target_rect = QRect(dx, dy, tw, th)
        src_rect = QRectF(curr.rect())

        # Optional subtle cursor tilt around center
        tilt_deg = self._cursor_x * 1.6 if self._config.hologram.cursor_tracking else 0.0
        if abs(tilt_deg) > 0.05:
            painter.save()
            cx = target_rect.center().x()
            cy = target_rect.center().y()
            painter.translate(cx, cy)
            painter.rotate(tilt_deg)
            painter.translate(-cx, -cy)

        # 3. Chromatic aberration ghost layers (CompositionMode_Plus, low alpha)
        if self._glitch_ticks > 0 or self._error_glitch_ticks > 0 or (self._speaking and self._smooth_speech > 0.58):
            jitter = round(self._rng.uniform(2.0, 5.0)) if (self._glitch_ticks > 0 or self._error_glitch_ticks > 0) else round(1.0 + self._smooth_speech * 1.5)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            if self._error_glitch_ticks > 0:
                red = self._red_ghosts.get(self._current_pose)
                if red is not None:
                    painter.setOpacity(effective_alpha * 0.45)
                    painter.drawPixmap(QRectF(target_rect.translated(jitter, 0)), red, QRectF(red.rect()))
            else:
                pose_key = self._mouth_pose if (self._speaking and self._mouth_pose in self._cyan_ghosts) else self._current_pose
                cyan = self._cyan_ghosts.get(pose_key)
                magenta = self._magenta_ghosts.get(pose_key)
                ghost_alpha = effective_alpha * (0.34 if self._glitch_ticks > 0 else 0.16 * self._smooth_speech)
                if cyan is not None:
                    painter.setOpacity(ghost_alpha)
                    painter.drawPixmap(QRectF(target_rect.translated(-jitter, 0)), cyan, QRectF(cyan.rect()))
                if magenta is not None:
                    painter.setOpacity(ghost_alpha)
                    painter.drawPixmap(QRectF(target_rect.translated(jitter, 0)), magenta, QRectF(magenta.rect()))
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        # 4. Materialize/dematerialize vertical clip (alpha-safe, bottom-up)
        if self._materialize_dir != 0 and self._materialize < 1.0:
            vis_h = max(1, round(th * self._materialize))
            clip_top = target_rect.bottom() - vis_h
            painter.save()
            painter.setClipRect(QRect(0, clip_top, self._size, vis_h + 4))

        # 5. Main figure crossfade
        if fade < 1.0 and prev is not None:
            painter.setOpacity(effective_alpha * (1.0 - fade))
            painter.drawPixmap(QRectF(target_rect), prev, QRectF(prev.rect()))

        painter.setOpacity(effective_alpha * fade)
        painter.drawPixmap(QRectF(target_rect), curr, src_rect)

        # 6. Natural blink overlay (uses blink sprite when available)
        if self._blink_timer >= self._next_blink_at:
            blink_pm = self._sprites.get("blink")
            if blink_pm is not None and self._current_pose in {"idle", "speaking_closed", "speaking_small", "speaking_wide", "speaking_o", "lonely_lean"}:
                painter.setOpacity(effective_alpha * 0.92)
                painter.drawPixmap(QRectF(target_rect), blink_pm, QRectF(blink_pm.rect()))

        if self._materialize_dir != 0 and self._materialize < 1.0:
            painter.restore()
            # Bright alpha-only leading edge during bottom-up materialize
            edge_y = target_rect.bottom() - round(th * self._materialize)
            edge_grad = QLinearGradient(0.0, float(edge_y - 6), 0.0, float(edge_y + 6))
            edge_grad.setColorAt(0.0, QColor(94, 242, 255, 0))
            edge_grad.setColorAt(0.5, QColor(94, 242, 255, int(140 * effective_alpha)))
            edge_grad.setColorAt(1.0, QColor(255, 79, 216, 0))
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            painter.setOpacity(1.0)
            painter.fillRect(QRectF(float(target_rect.left()), float(edge_y - 6), float(tw), 12.0), edge_grad)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        # 7. Soft vocal-energy aura near throat/face while speaking
        if self._speaking and self._smooth_speech > 0.05:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            voice_glow = QRadialGradient(
                QPointF(target_rect.center().x(), target_rect.y() + th * 0.36),
                tw * (0.14 + 0.07 * self._smooth_speech),
            )
            voice_glow.setColorAt(0.0, QColor(94, 242, 255, int(52 * self._smooth_speech)))
            voice_glow.setColorAt(0.6, QColor(255, 79, 216, int(28 * self._smooth_speech)))
            voice_glow.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.setOpacity(1.0)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(voice_glow)
            painter.drawEllipse(
                QPointF(target_rect.center().x(), target_rect.y() + th * 0.36),
                tw * (0.14 + 0.07 * self._smooth_speech),
                tw * (0.10 + 0.05 * self._smooth_speech),
            )
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        # 8. Soft-feathered horizontal glitch slice (high quality only, never >2 frames over face)
        if self._glitch_ticks > 0 and self._effective_quality == "high" and self._glitch_ticks % 2 == 0:
            slice_y = self._rng.uniform(0.55, 0.85)  # keep torso/shoulders, avoid obscuring face
            slice_h_frac = 0.07
            src_slice = QRectF(
                0.0,
                curr.height() * slice_y,
                float(curr.width()),
                curr.height() * slice_h_frac,
            )
            shift_x = round(self._rng.uniform(-4.0, 4.0))
            dst_slice = QRectF(
                float(target_rect.left() + shift_x),
                target_rect.top() + th * slice_y,
                float(tw),
                th * slice_h_frac,
            )
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            painter.setOpacity(effective_alpha * 0.22)
            painter.drawPixmap(dst_slice, curr, src_slice)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        if abs(tilt_deg) > 0.05:
            painter.restore()

        # 9. Animated Joi fingertip ripple when reaching
        if is_reaching:
            tip = QPointF(w * 0.62 + reach_x * 1.3, h * 0.44 + bob_y * 0.7 + lean_y)
            progress = (self._finger_phase / (math.pi * 2.0)) % 1.0
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            for idx, color in enumerate((QColor(94, 242, 255), QColor(255, 79, 216))):
                ring_t = (progress + idx * 0.5) % 1.0
                radius = 5.0 + ring_t * 22.0
                alpha = (1.0 - ring_t) * 0.58 * effective_alpha
                color.setAlphaF(max(0.0, min(1.0, alpha)))
                painter.setOpacity(1.0)
                painter.setPen(QPen(color, 1.4))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(tip, radius, radius)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        # 10. Volumetric dust particles & WORKING data motes
        if self._config.hologram.particles and self._effective_quality != "low":
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            painter.setPen(Qt.PenStyle.NoPen)
            for pt in self._particles:
                if pt.is_mote and self._mood is not HologramMood.WORKING:
                    continue
                twinkle = 0.55 + 0.45 * math.sin(pt.phase)
                p_alpha = pt.alpha * twinkle * effective_alpha
                col = QColor(255, 79, 216, int(p_alpha * 255)) if pt.is_mote else QColor(94, 242, 255, int(p_alpha * 255))
                painter.setBrush(col)
                painter.drawEllipse(QPointF(pt.x * w, pt.y * h), pt.r, pt.r)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        # 11. Optional alpha-only shimmer (never opaque black/white, never hard 1px lines)
        if self._config.hologram.scanlines and self._shimmer_tile is not None:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            painter.setOpacity(0.55)
            y = -16.0 + self._scan_offset
            while y < h:
                painter.drawPixmap(0, round(y), self._shimmer_tile)
                y += 32.0
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
