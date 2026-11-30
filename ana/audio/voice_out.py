"""Expressive voice output (TTS) for Ana.

Synthesis runs on a background worker thread; playback runs on the Qt UI
thread via QMediaPlayer so `started` and `finished` signals always coordinate
cleanly with microphone echo-gating.
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import wave
from pathlib import Path

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, QUrl, pyqtSignal, pyqtSlot
from PyQt6.QtMultimedia import QAudioOutput, QMediaDevices, QMediaPlayer

from ana.core.config import Config
from ana.core.keys import GeminiKeyPool

log = logging.getLogger(__name__)

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0

EMOTION_CUES: dict[str, str] = {
    "lonely_fix": "Speak softly, tenderly, intimately, with quiet concern and warmth",
    "empathetic": "Speak gently, calmly, with deep empathy and unhurried reassurance",
    "quiet_comfort": "Speak very softly and slowly, like sitting close in a quiet room",
    "guarded_deflection": "Speak with gentle knowing warmth and a soft, perceptive half-smile",
    "playful_tease": "Speak lightly, affectionately, with subtle wit and a warm smile",
    "proud_warmth": "Speak warmly and brightly, genuinely proud and affectionate",
    "warm": "Speak warmly, softly, and naturally, like a close companion",
    "attentive": "Speak softly and curiously, listening closely",
    "playful": "Speak lightly, affectionately, with a gentle smile in your voice",
    "reflective": "Speak quietly, thoughtfully, with soft poetic calm",
}

_MARKDOWN_EMPHASIS = re.compile(r"[*_`~]+")


def clean_for_speech(text: str) -> str:
    """Strip markdown formatting so TTS never speaks literal punctuation."""
    stripped = _MARKDOWN_EMPHASIS.sub("", text or "")
    return " ".join(stripped.split()).strip()


class _SynthJob(QRunnable):
    def __init__(self, fn) -> None:
        super().__init__()
        self._fn = fn

    def run(self) -> None:
        self._fn()


class VoiceResponder(QObject):
    """Speaks Ana's replies aloud using neural TTS with offline SAPI fallback."""

    started = pyqtSignal()
    finished = pyqtSignal()
    failed = pyqtSignal(str)

    _worker_ready = pyqtSignal(str, object)  # path, cancel_token
    _worker_failed = pyqtSignal(str, object)

    def __init__(self, config: Config, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._config = config
        self._key_pool = GeminiKeyPool(config.root)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._cancel_lock = threading.Lock()
        self._active_cancel: threading.Event | None = None
        self._shutting_down = False
        self._muted = not config.tts.enabled
        self._current_file: Path | None = None

        self._output = QAudioOutput(self)
        self._output.setVolume(max(0.0, min(1.0, config.sounds.volume)))
        self._player = QMediaPlayer(self)
        self._player.setAudioOutput(self._output)
        self._player.mediaStatusChanged.connect(self._on_media_status)
        self._player.errorOccurred.connect(self._on_media_error)

        self._worker_ready.connect(self._play_file)
        self._worker_failed.connect(self._on_synth_failed)

    @property
    def enabled(self) -> bool:
        return self._config.tts.enabled and not self._muted

    def set_muted(self, muted: bool) -> None:
        self._muted = muted
        self._output.setMuted(muted)
        if muted:
            self.stop()

    def speak(self, text: str, emotion: str = "warm") -> bool:
        """Synthesize and play `text`. Returns False if TTS is off or empty."""
        cleaned = clean_for_speech(text)
        if not cleaned or not self.enabled or self._shutting_down:
            return False

        self.stop()
        token = threading.Event()
        with self._cancel_lock:
            self._active_cancel = token
        self._pool.start(_SynthJob(lambda: self._synthesize(cleaned, emotion, token)))
        return True

    def stop(self) -> None:
        with self._cancel_lock:
            if self._active_cancel is not None:
                self._active_cancel.set()
        self._player.stop()
        self._cleanup_file()

    def shutdown(self, timeout_ms: int = 2000) -> None:
        self._shutting_down = True
        self.stop()
        self._pool.waitForDone(timeout_ms)

    # Worker synthesis

    def _emit_safe(self, signal, *args) -> None:
        if self._shutting_down:
            return
        try:
            signal.emit(*args)
        except RuntimeError:
            pass

    def _synthesize(self, text: str, emotion: str, token: threading.Event) -> None:
        if token.is_set() or self._shutting_down:
            return

        provider = self._config.tts.provider
        path: Path | None = None

        if provider == "gemini":
            path = self._synth_gemini(text, emotion)
        elif provider == "edge":
            path = self._synth_edge(text)

        if path is None and provider != "sapi" and not token.is_set():
            if provider != "edge":
                path = self._synth_edge(text)
            if path is None:
                path = self._synth_sapi(text)
        elif path is None and provider == "sapi":
            path = self._synth_sapi(text)

        if token.is_set() or self._shutting_down:
            if path is not None:
                path.unlink(missing_ok=True)
            return

        if path is None:
            self._emit_safe(self._worker_failed, "Voice synthesis unavailable", token)
            return

        self._emit_safe(self._worker_ready, str(path), token)

    def _synth_gemini(self, text: str, emotion: str) -> Path | None:
        candidates = self._key_pool.candidates(self._config.tts.model)
        if not candidates:
            return None
        try:
            from google import genai
            from google.genai import types
        except ImportError:
            return None

        cue = EMOTION_CUES.get(emotion, EMOTION_CUES["warm"])
        prompt = f"{cue}: {text}"
        for key_num, api_key in candidates:
            try:
                client = genai.Client(api_key=api_key)
                response = client.models.generate_content(
                    model=self._config.tts.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_modalities=["AUDIO"],
                        speech_config=types.SpeechConfig(
                            voice_config=types.VoiceConfig(
                                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                    voice_name=self._config.tts.voice_name
                                )
                            )
                        ),
                        http_options=types.HttpOptions(
                            timeout=max(10_000, int(self._config.tts.timeout_s * 1000))
                        ),
                    ),
                )
                parts = response.candidates[0].content.parts
                audio_bytes = next(
                    (p.inline_data.data for p in parts if getattr(p, "inline_data", None)),
                    None,
                )
                if audio_bytes:
                    self._key_pool.mark_success(key_num, self._config.tts.model)
                    return _write_pcm_wav(audio_bytes, sample_rate=24000)
            except Exception as exc:  # noqa: BLE001
                self._key_pool.mark_failure(key_num, exc, self._config.tts.model)
        return None

    def _synth_edge(self, text: str) -> Path | None:
        try:
            import asyncio

            import edge_tts

            fd, name = tempfile.mkstemp(suffix=".mp3", prefix="ana_tts_")
            os.close(fd)
            out = Path(name)

            async def _run() -> None:
                comm = edge_tts.Communicate(
                    text,
                    voice=self._config.tts.edge_voice,
                    rate="-6%",
                    pitch="-2Hz",
                )
                await comm.save(str(out))

            asyncio.run(_run())
            if out.is_file() and out.stat().st_size > 0:
                return out
            out.unlink(missing_ok=True)
            return None
        except (ImportError, OSError, RuntimeError, ValueError):
            return None

    def _synth_sapi(self, text: str) -> Path | None:
        if sys.platform != "win32":
            return None
        fd, name = tempfile.mkstemp(suffix=".wav", prefix="ana_sapi_")
        os.close(fd)
        out = Path(name)
        safe_text = text.replace("'", "''")
        safe_path = str(out).replace("'", "''")
        ps_script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "try { $s.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::Female) } catch {}; "
            "$s.Rate = -1; "
            f"$s.SetOutputToWaveFile('{safe_path}'); "
            f"$s.Speak('{safe_text}'); "
            "$s.Dispose()"
        )
        try:
            completed = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=max(5.0, self._config.tts.timeout_s),
                check=False,
                creationflags=_NO_WINDOW,
            )
            if completed.returncode == 0 and out.is_file() and out.stat().st_size > 44:
                return out
        except (OSError, subprocess.SubprocessError):
            log.warning("Windows SAPI TTS failed")
        out.unlink(missing_ok=True)
        return None

    # UI thread playback

    @pyqtSlot(str, object)
    def _play_file(self, path_str: str, token: threading.Event) -> None:
        path = Path(path_str)
        if token.is_set() or self._shutting_down or self._muted:
            path.unlink(missing_ok=True)
            return
        self._cleanup_file()
        self._current_file = path
        default_out = QMediaDevices.defaultAudioOutput()
        if not default_out.isNull():
            self._output.setDevice(default_out)
        self._player.setSource(QUrl.fromLocalFile(str(path)))
        self.started.emit()
        self._player.play()

    @pyqtSlot(str, object)
    def _on_synth_failed(self, message: str, token: threading.Event) -> None:
        if token.is_set() or self._shutting_down:
            return
        self.failed.emit(message)
        self.finished.emit()

    def _on_media_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if status in (
            QMediaPlayer.MediaStatus.EndOfMedia,
            QMediaPlayer.MediaStatus.InvalidMedia,
        ):
            self._cleanup_file()
            self.finished.emit()

    def _on_media_error(self, _error: QMediaPlayer.Error, message: str) -> None:
        log.warning("TTS playback error: %s", message)
        self._cleanup_file()
        self.finished.emit()

    def _cleanup_file(self) -> None:
        path = self._current_file
        self._current_file = None
        if path is not None:
            self._player.setSource(QUrl())
            try:
                path.unlink(missing_ok=True)
            except OSError:
                log.debug("Could not remove temp TTS file %s yet", path)


def _write_pcm_wav(pcm_bytes: bytes, sample_rate: int = 24000) -> Path:
    fd, name = tempfile.mkstemp(suffix=".wav", prefix="ana_tts_")
    os.close(fd)
    path = Path(name)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm_bytes)
    return path
