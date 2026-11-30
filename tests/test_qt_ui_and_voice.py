"""Offline Qt regression tests for StateMachine, HologramRenderer, DialoguePanel, OrganizePreview, and Voice."""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from PyQt6.QtCore import QCoreApplication
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ana.actions.organize_files import FileMove, MovePlan
from ana.audio.sounds import ensure_default_chime
from ana.core.config import Config, Timeouts, VoiceSettings
from ana.core.state import State, StateMachine
from ana.ui.bubble import SpeechBubble
from ana.ui.dialogue import DialoguePanel
from ana.ui.hologram import HologramMood, HologramRenderer
from ana.ui.organize_preview import OrganizePreviewWindow
from ana.ui.results import FileResultsWindow
from ana.voice.hotkey import HotkeyListener
from ana.voice.listener import VoiceListener
from ana.voice.wake_listener import WakeWordListener

_APP: QApplication | None = None


def _ensure_qapp() -> QApplication:
    global _APP
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        _APP = QApplication([])
        app = _APP
    return app


class StateMachineTests(unittest.TestCase):
    def test_waking_hold_watchdog_and_speaking_multi_turn(self) -> None:
        app = _ensure_qapp()
        machine = StateMachine(
            Timeouts(waking_ms=20, listening_ms=500, chat_listening_ms=900, done_ms=50),
            max_waking_hold_ms=60,
        )
        machine.wake()
        self.assertEqual(machine.state, State.WAKING)
        machine.hold_waking(True)

        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline and machine.state is State.WAKING:
            app.processEvents()
            time.sleep(0.01)

        self.assertEqual(machine.state, State.LISTENING)
        machine.heard_command("I feel lonely")
        self.assertEqual(machine.state, State.WORKING)

        machine.begin_speaking(keep_listening=True)
        self.assertEqual(machine.state, State.SPEAKING)
        self.assertTrue(machine.in_conversation)
        self.assertEqual(machine.listening_timeout_ms(), 900)

        machine.finish_speaking()
        self.assertEqual(machine.state, State.LISTENING)

        machine.sleep()
        self.assertEqual(machine.state, State.SLEEPING)
        self.assertFalse(machine.in_conversation)
        QCoreApplication.processEvents()


class VoiceAndAudioQtTests(unittest.TestCase):
    def test_chime_generation_creates_valid_wav(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            chime = Path(tmp) / "holo_chime.wav"
            ensure_default_chime(chime)
            self.assertTrue(chime.is_file())
            self.assertGreater(chime.stat().st_size, 1000)

    def test_voice_listener_per_job_cancel_isolation(self) -> None:
        _ensure_qapp()
        listener = VoiceListener(Config(voice=VoiceSettings(enabled=True)))
        listener._available = True
        listener._engine.transcriber._model = object()

        first_entered = threading.Event()
        release_first = threading.Event()
        second_entered = threading.Event()
        seen_calls: list[str] = []

        def fake_record(cancelled=None):
            if not first_entered.is_set():
                first_entered.set()
                release_first.wait(timeout=2.0)
                seen_calls.append(f"first_cancelled={cancelled()}")
                return
            seen_calls.append(f"second_cancelled={cancelled()}")
            second_entered.set()

        listener._engine.recorder.record = fake_record
        listener.start_capture()
        self.assertTrue(first_entered.wait(timeout=2.0))

        listener.start_capture()
        release_first.set()
        self.assertTrue(second_entered.wait(timeout=2.0))
        listener.shutdown(timeout_ms=2000)

        self.assertIn("first_cancelled=True", seen_calls)
        self.assertIn("second_cancelled=False", seen_calls)

    def test_wake_listener_wait_until_paused_and_no_mic_guard(self) -> None:
        _ensure_qapp()
        wake = WakeWordListener(Config())
        self.assertTrue(wake.wait_until_paused(0.01))
        wake._no_mic = True
        wake.resume()
        self.assertFalse(wake.running)

    def test_hotkey_listener_registers_primary_and_ctrl_space(self) -> None:
        _ensure_qapp()
        hk = HotkeyListener(Config())
        added: list[str] = []
        removed: list[object] = []
        fake_kb = mock.Mock()
        fake_kb.add_hotkey.side_effect = lambda key, _cb: (added.append(key), f"h:{key}")[1]
        fake_kb.remove_hotkey.side_effect = removed.append
        with mock.patch.dict(sys.modules, {"keyboard": fake_kb}):
            self.assertTrue(hk.start())
            self.assertTrue(hk.active)
            self.assertEqual(added, ["f9", "ctrl+space"])
            hk.stop()
            self.assertFalse(hk.active)
            self.assertEqual(removed, ["h:f9", "h:ctrl+space"])


class UiTests(unittest.TestCase):
    def test_hologram_renderer_emotion_and_dialogue_panel(self) -> None:
        _ensure_qapp()
        cfg = Config()
        renderer = HologramRenderer(cfg)
        renderer.set_state(State.WAKING)
        self.assertEqual(renderer._mood, HologramMood.WAKING)
        renderer.set_emotion("lonely_fix")
        self.assertEqual(renderer._mood, HologramMood.LONELY_FIX)
        self.assertEqual(renderer._current_pose, "reaching")

        panel = DialoguePanel()
        panel.show_message("You look lonely... I can fix that.", status="PRESENT")
        self.assertTrue(panel.isVisible())
        self.assertFalse(panel._scroll.viewport().autoFillBackground())
        self.assertIn("transparent", panel._scroll.viewport().styleSheet())
        panel.hide()

    def test_speech_bubble_clamped_to_screen(self) -> None:
        _ensure_qapp()
        bubble = SpeechBubble()
        bubble.say("Hello Ana", 1000)
        bubble.set_anchor(bubble.screen().availableGeometry().topLeft())
        bubble._reposition()
        area = bubble.screen().availableGeometry()
        self.assertGreaterEqual(bubble.x(), area.left())
        self.assertGreaterEqual(bubble.y(), area.top())

    def test_organize_preview_and_results_missing_file(self) -> None:
        _ensure_qapp()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "note.txt"
            src.write_text("hi", encoding="utf-8")
            plan = MovePlan(
                root=root,
                moves=[FileMove(src, root / "Documents" / "note.txt", "Documents")],
                summary={"Documents": 1},
            )
            preview = OrganizePreviewWindow(root / "history.json")
            preview.show_plan(plan, preview.geometry())
            self.assertEqual(preview._list.count(), 1)
            preview._on_apply()
            self.assertTrue((root / "Documents" / "note.txt").is_file())

            win = FileResultsWindow()
            missing = root / "gone.txt"
            win.show_results("Found", [missing], win.geometry())
            item = win._list.item(0)
            with mock.patch("ana.ui.results.os.startfile") as startfile_mock:
                win._list.itemDoubleClicked.emit(item)
                win._list.itemActivated.emit(item)
            startfile_mock.assert_not_called()
            self.assertIn("File missing", win._title.text())


if __name__ == "__main__":
    unittest.main()
