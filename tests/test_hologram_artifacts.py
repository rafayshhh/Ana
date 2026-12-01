"""Offscreen artifact regression test for HologramRenderer.

Renders HologramRenderer in every State and emotion over a pure magenta
(#FF00FF) background, saves PNGs, and asserts:
1. No near-black or near-white opaque pixels outside the figure silhouette.
2. No horizontal 1-pixel line artifacts across the background.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ana.core.config import load_config
from ana.core.state import State
from ana.ui.hologram import HologramRenderer

_APP: QApplication | None = None


def _ensure_qapp() -> QApplication:
    global _APP
    app = QApplication.instance()
    if app is None:
        _APP = QApplication([])
        app = _APP
    return app


def _render_over_magenta(renderer: HologramRenderer) -> QImage:
    w, h = renderer.width(), renderer.height()
    holo_layer = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    holo_layer.fill(0)
    hp = QPainter(holo_layer)
    renderer.render(hp)
    hp.end()

    canvas = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    canvas.fill(QColor(255, 0, 255, 255))
    cp = QPainter(canvas)
    cp.drawImage(0, 0, holo_layer)
    cp.end()
    return canvas


def _assert_no_line_or_matte_artifacts(test: unittest.TestCase, img: QImage, label: str) -> None:
    rgba = img.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = rgba.width(), rgba.height()
    ptr = rgba.bits()
    ptr.setsize(rgba.sizeInBytes())
    arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4)).copy()
    rgb = arr[..., :3].astype(np.int16)

    # Pure magenta background pixels: R>240, G<15, B>240.
    # Outer margin (top 8% and left/right 8% strips) must never contain
    # near-black or near-white opaque pixels or horizontal 1px line artifacts.
    margin_mask = np.zeros((h, w), dtype=bool)
    mh = max(4, int(h * 0.08))
    mw = max(4, int(w * 0.08))
    margin_mask[:mh, :] = True
    margin_mask[:, :mw] = True
    margin_mask[:, w - mw :] = True

    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    near_black = (r < 32) & (g < 32) & (b < 32) & margin_mask
    near_white = (r > 228) & (g > 228) & (b > 228) & margin_mask
    test.assertEqual(
        int(np.sum(near_black)),
        0,
        f"{label}: found near-black pixels in outer margin",
    )
    test.assertEqual(
        int(np.sum(near_white)),
        0,
        f"{label}: found near-white pixels in outer margin",
    )

    # Check for horizontal 1px line artifacts in the outer left/right strips:
    # A scanline artifact creates rows where >50% of the left/right margin pixels
    # deviate sharply from pure magenta (green channel > 25 or R/B < 200) while
    # adjacent rows do not.
    non_magenta = (g > 25) | (r < 190) | (b < 190)
    lr_strip = np.concatenate([non_magenta[:, :mw], non_magenta[:, w - mw :]], axis=1)
    row_hit_frac = lr_strip.mean(axis=1)
    bad_rows = np.where(row_hit_frac > 0.5)[0]
    test.assertEqual(
        len(bad_rows),
        0,
        f"{label}: detected horizontal line artifacts on rows {bad_rows.tolist()}",
    )


class HologramArtifactTests(unittest.TestCase):
    def test_offscreen_render_all_states_and_emotions_clean(self) -> None:
        _ensure_qapp()
        cfg = load_config(Path(__file__).resolve().parents[1])
        renderer = HologramRenderer(cfg)

        with tempfile.TemporaryDirectory() as tmpdir:
            out_dir = Path(tmpdir)
            for state in State:
                renderer.set_state(state)
                renderer._fade = 1.0
                renderer._materialize_dir = 0
                renderer._materialize = 1.0
                if state is State.SPEAKING:
                    renderer.set_speaking(True)
                    renderer.set_speech_frame(0.7, "wide")
                    renderer._mouth_fade = 1.0
                img = _render_over_magenta(renderer)
                out_path = out_dir / f"state_{state.name.lower()}.png"
                self.assertTrue(img.save(str(out_path), "PNG"))
                self.assertGreater(out_path.stat().st_size, 100)
                _assert_no_line_or_matte_artifacts(self, img, f"state={state.name}")

            for emotion in ("lonely_fix", "warm", "thinking", "surprised", "error"):
                renderer.set_emotion(emotion)
                renderer._fade = 1.0
                img = _render_over_magenta(renderer)
                out_path = out_dir / f"emotion_{emotion}.png"
                self.assertTrue(img.save(str(out_path), "PNG"))
                _assert_no_line_or_matte_artifacts(self, img, f"emotion={emotion}")


if __name__ == "__main__":
    unittest.main()
