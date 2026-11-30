"""QApplication setup: wires Ana's hologram, brain, TTS, state machine, voice, and tray."""

from __future__ import annotations

import logging
import threading
from datetime import datetime

from dotenv import load_dotenv
from PyQt6.QtCore import QLockFile, QObject, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from ana.actions.delete_file import DeletePlan, send_to_recycle_bin
from ana.actions.organize_files import MovePlan
from ana.actions.play_song import update_yt_dlp
from ana.audio.sounds import SoundPlayer
from ana.audio.voice_out import VoiceResponder
from ana.core.autostart import disable as disable_autostart
from ana.core.autostart import enable as enable_autostart
from ana.core.autostart import is_enabled as autostart_enabled
from ana.core.config import Config, load_config
from ana.core.eq import time_bucket
from ana.core.log import setup_logging
from ana.core.runner import CommandRunner, TurnOutcome
from ana.core.state import State, StateMachine
from ana.ui.organize_preview import OrganizePreviewWindow
from ana.ui.results import FileResultsWindow
from ana.ui.window import AnaWindow
from ana.voice.hotkey import HotkeyListener
from ana.voice.listener import LOADING_MESSAGE, VoiceListener
from ana.voice.wake_listener import WakeWordListener

log = logging.getLogger(__name__)

# Quiet gap after audio playback before the microphone reopens.
AUDIO_TAIL_MS = 150


def _build_tray(
    config: Config,
    window: AnaWindow,
    machine: StateMachine,
    on_mute_toggled,
    on_sounds_toggled,
    on_tts_toggled,
    on_clear_memory,
    on_update_ytdlp,
) -> QSystemTrayIcon:
    tray = QSystemTrayIcon(QIcon(str(config.hologram_path("warm_smile"))))
    tray.setToolTip("Ana")

    menu = QMenu()
    menu.addAction(f"Wake Ana ({config.voice.hotkey.upper()})", machine.wake)
    mute = menu.addAction("Mute microphone")
    mute.setCheckable(True)
    mute.toggled.connect(on_mute_toggled)

    tts_action = menu.addAction("Voice replies (TTS)")
    tts_action.setCheckable(True)
    tts_action.setChecked(config.tts.enabled)
    tts_action.toggled.connect(on_tts_toggled)

    chime_action = menu.addAction("Hologram chimes")
    chime_action.setCheckable(True)
    chime_action.setChecked(config.sounds.enabled)
    chime_action.toggled.connect(on_sounds_toggled)

    start_with_windows = menu.addAction("Start with Windows")
    start_with_windows.setCheckable(True)

    def refresh_autostart() -> None:
        start_with_windows.blockSignals(True)
        start_with_windows.setChecked(autostart_enabled())
        start_with_windows.blockSignals(False)

    def on_autostart(checked: bool) -> None:
        try:
            if checked:
                enable_autostart()
            else:
                disable_autostart()
            log.info("Start with Windows %s", "on" if checked else "off")
        except OSError:
            log.exception("Could not change Start with Windows")
            refresh_autostart()

    menu.aboutToShow.connect(refresh_autostart)
    start_with_windows.toggled.connect(on_autostart)
    menu.addSeparator()
    menu.addAction("Clear Memory", on_clear_memory)
    menu.addAction("Update yt-dlp", on_update_ytdlp)
    menu.addAction("Show Ana", window.show)
    menu.addAction("Hide Ana", window.hide)
    menu.addSeparator()
    menu.addAction("Quit", QApplication.quit)
    tray.setContextMenu(menu)
    tray.mute_action = mute

    tray.activated.connect(
        lambda reason: window.show()
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick
        else None
    )
    tray.show()
    return tray


def run(autostart: bool = False) -> int:
    config = load_config()
    load_dotenv(config.root / ".env")
    setup_logging(config.log_path)
    log.info("Starting Ana")

    app = QApplication([])
    app.setApplicationName("Ana")
    app.setQuitOnLastWindowClosed(False)

    instance_lock = QLockFile(str(config.log_path.parent / "ana.instance.lock"))
    if not instance_lock.tryLock(0):
        log.info("Ana is already running; this launch is exiting")
        return 0
    app.instance_lock = instance_lock

    machine = StateMachine(config.timeouts, parent=app)
    window = AnaWindow(config)
    runner = CommandRunner(config, parent=app)
    results = FileResultsWindow()
    organize_preview = OrganizePreviewWindow(config.organize_history_path)
    services: dict = {}

    def on_state(state: State) -> None:
        """Hand the microphone cleanly between WakeWordListener, VoiceListener, and TTS."""
        voice = services.get("voice")
        wake_word = services.get("wake_word")
        sounds = services.get("sounds")
        tts = services.get("tts")
        if voice is None or wake_word is None or sounds is None:
            return

        if state is State.LISTENING:
            wake_word.pause()
            if tts is not None:
                tts.stop()
            if voice.enabled:
                machine.hold_listening(True)
                voice.start_capture()
            return

        voice.cancel()
        if state is not State.SPEAKING and tts is not None:
            tts.stop()
        if (
            state is State.SLEEPING
            and not sounds.is_playing
            and not wake_word.muted
        ):
            wake_word.resume()
        else:
            wake_word.pause()

    def on_audio_cue(state: State) -> None:
        sounds = services.get("sounds")
        if sounds is None:
            return
        if state is State.WAKING:
            machine.hold_waking(True)
            sounds.play_wake()
            _show_wake_presence()
        elif state is State.WORKING:
            sounds.play_task()

    def _show_wake_presence() -> None:
        if machine.in_conversation:
            return
        mem = runner.brain.memory
        loops = mem.open_loops()
        bucket = time_bucket(datetime.now().hour)
        name = mem.user_name()
        prefix = f"Hey {name}" if name else "Hey"
        if loops:
            greeting = f"{prefix}... how did things go with {loops[-1]}?"
        elif bucket == "late_night":
            greeting = f"{prefix}... up late again? Talk to me."
        else:
            return
        window.show_dialogue(greeting, status="with you", duration_ms=config.ui.bubble_ms)

    def resume_wake_word() -> None:
        sounds = services.get("sounds")
        wake_word = services.get("wake_word")
        if sounds is None or wake_word is None:
            return
        if sounds.is_playing or wake_word.muted or machine.state is not State.SLEEPING:
            return
        wake_word.resume()

    def on_playing(playing: bool) -> None:
        wake_word = services.get("wake_word")
        if wake_word is None:
            return
        if playing:
            wake_word.pause()
        else:
            QTimer.singleShot(AUDIO_TAIL_MS, resume_wake_word)

    def on_mute_toggled(muted: bool) -> None:
        wake_word = services.get("wake_word")
        sounds = services.get("sounds")
        voice = services.get("voice")
        if wake_word is None or sounds is None or voice is None:
            return
        wake_word.set_muted(muted)
        window.set_muted(muted)
        if muted:
            voice.cancel()
            if machine.state is State.LISTENING:
                machine.hold_listening(False)
            window.say("microphone muted")
        else:
            window.say("microphone on")
            if machine.state is State.SLEEPING and not sounds.is_playing:
                wake_word.resume()

    def on_recognized(text: str) -> None:
        if config.stt.log_transcripts:
            log.info("Heard %r", text)
        else:
            log.info("Heard a command (%d words)", len(text.split()))
        window.say(f'"{text}"')
        machine.hold_listening(False)
        machine.heard_command(text)

    def on_voice_failed(message: str) -> None:
        log.info("Voice unavailable: %s", message)
        window.say(message)
        machine.hold_listening(False)

    def on_typed(text: str) -> None:
        voice = services.get("voice")
        if voice is not None:
            voice.cancel()
        machine.heard_command(text)

    def on_clear_memory() -> None:
        runner.brain.memory.clear()
        window.say("Memory cleared")
        log.info("Cleared Ana conversation memory")

    def on_outcome(outcome: TurnOutcome) -> None:
        """Render Ana's emotional reply, hologram pose, TTS voice, and action windows."""
        resp = outcome.response
        act = outcome.action_result

        window.show_emotion(resp.emotion)
        sounds = services.get("sounds")
        if resp.emotion == "lonely_fix" and sounds is not None:
            sounds.play_lonely_cue()

        if act is not None:
            if act.files:
                results.show_results(act.message, act.files, window.frameGeometry())
            if isinstance(act.plan, MovePlan):
                organize_preview.show_plan(act.plan, window.frameGeometry())
            elif isinstance(act.plan, DeletePlan):
                choice = QMessageBox.question(
                    window,
                    "Confirm Delete",
                    f"Move this file to the Recycle Bin?\n\n{act.plan.target}",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if choice == QMessageBox.StandardButton.Yes:
                    if send_to_recycle_bin(act.plan.target):
                        window.say(f"Moved {act.plan.target.name} to Recycle Bin.")
                    else:
                        window.say(f"Could not delete {act.plan.target.name}.")
                else:
                    window.say("Delete cancelled. File kept.")
            display_text = resp.reply if resp.reply and act.ok else (act.message or resp.reply)
        else:
            display_text = resp.reply

        if resp.action == "sleep":
            window.show_dialogue(display_text, status="RESTING", duration_ms=config.ui.bubble_ms)
            tts = services.get("tts")
            if tts is not None and tts.speak(display_text, resp.emotion):
                machine.begin_speaking(keep_listening=False)
            else:
                machine.sleep()
            return

        if display_text:
            duration = None if resp.keep_listening else config.ui.bubble_ms
            window.show_dialogue(display_text, status="with you", duration_ms=duration)

        tts = services.get("tts")
        if tts is not None and display_text and tts.speak(display_text, resp.emotion):
            machine.begin_speaking(keep_listening=resp.keep_listening)
        else:
            machine.command_finished(keep_listening=resp.keep_listening)

    organize_preview.action_completed.connect(
        lambda msg: window.show_dialogue(msg, status="ORGANIZED", duration_ms=config.ui.bubble_ms)
    )

    machine.state_changed.connect(window.show_state)
    machine.state_changed.connect(on_state)
    machine.state_changed.connect(on_audio_cue)
    machine.command_requested.connect(runner.submit)
    runner.completed.connect(on_outcome)

    window.command_entered.connect(on_typed)
    window.typing.connect(machine.keep_listening)
    window.sleep_requested.connect(machine.sleep)
    window.clear_memory_requested.connect(on_clear_memory)
    window.quit_requested.connect(app.quit)

    def start_speech_and_audio() -> None:
        if services.get("ready"):
            return
        wake_word = WakeWordListener(config, parent=app)
        voice = VoiceListener(
            config,
            before_record=lambda: wake_word.wait_until_paused(0.5),
            parent=app,
        )
        hotkey = HotkeyListener(config, parent=app)
        sounds = SoundPlayer(config, parent=app)
        tts = VoiceResponder(config, parent=app)
        services.update(
            voice=voice,
            hotkey=hotkey,
            wake_word=wake_word,
            sounds=sounds,
            tts=tts,
            ready=True,
        )

        def on_sounds_toggled(on: bool) -> None:
            sounds.set_muted(not on)
            log.info("Hologram chimes %s", "on" if on else "off")

        def on_tts_toggled(on: bool) -> None:
            tts.set_muted(not on)
            log.info("Voice replies (TTS) %s", "on" if on else "off")

        class _UpdateNotice(QObject):
            finished = pyqtSignal(str)

        notice = _UpdateNotice(app)
        notice.finished.connect(window.say)
        app.ytdlp_notice = notice

        def on_update_ytdlp() -> None:
            window.say("Updating yt-dlp...")

            def work() -> None:
                notice.finished.emit(update_yt_dlp())

            threading.Thread(target=work, name="ana-ytdlp-update", daemon=True).start()

        sounds.wake_finished.connect(
            lambda: QTimer.singleShot(AUDIO_TAIL_MS, lambda: machine.hold_waking(False))
        )
        sounds.playing_changed.connect(on_playing)

        tts.started.connect(lambda: window.set_speaking(True))
        tts.finished.connect(lambda: window.set_speaking(False))
        tts.finished.connect(lambda: QTimer.singleShot(AUDIO_TAIL_MS, machine.finish_speaking))

        voice.model_loading.connect(lambda: window.say(LOADING_MESSAGE))
        voice.recognized.connect(on_recognized)
        voice.failed.connect(on_voice_failed)
        wake_word.detected.connect(machine.wake)
        wake_word.failed.connect(on_voice_failed)
        hotkey.pressed.connect(machine.wake)
        window.wake_requested.connect(machine.wake)
        app.aboutToQuit.connect(voice.cancel)
        app.aboutToQuit.connect(wake_word.pause)
        app.aboutToQuit.connect(tts.stop)

        tray = _build_tray(
            config,
            window,
            machine,
            on_mute_toggled,
            on_sounds_toggled,
            on_tts_toggled,
            on_clear_memory,
            on_update_ytdlp,
        )
        app.tray = tray

        hotkey.start()
        voice.preload()
        if machine.state is State.SLEEPING and not wake_word.muted and not sounds.is_playing:
            wake_word.resume()
        log.info("Speech, hologram, and TTS are ready")

    window.show()
    window.raise_()
    window.activateWindow()
    window.setFocus()
    window.show_state(State.SLEEPING)

    delay = config.autostart_delay_seconds if autostart else 0
    if delay > 0:
        log.info("Waiting %s seconds before speech and audio", delay)
        window.say("waking hologram...", duration_ms=delay * 1000)
        QTimer.singleShot(delay * 1000, start_speech_and_audio)
    else:
        start_speech_and_audio()

    exit_code = app.exec()

    log.info("Shutting down")
    hotkey = services.get("hotkey")
    wake_word = services.get("wake_word")
    voice = services.get("voice")
    tts = services.get("tts")
    if hotkey is not None:
        hotkey.stop()
    if wake_word is not None:
        wake_word.stop()
    if voice is not None:
        voice.shutdown()
    if tts is not None:
        tts.shutdown()
    sounds = services.get("sounds")
    if sounds is not None:
        sounds.stop()
    runner.shutdown()
    log.info("Ana stopped")
    logging.shutdown()
    return exit_code
