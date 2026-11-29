"""Record five seconds and transcribe them with Groq Whisper.

Run from the project root:

    .\\.venv\\Scripts\\python.exe tools\\test_groq_stt.py

The key is read from .env and is never printed.
"""

from __future__ import annotations

import os
import tempfile
import time
import wave
from pathlib import Path

import numpy as np
import requests
import sounddevice as sd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
URL = "https://api.groq.com/openai/v1/audio/transcriptions"
PROMPT = (
    "Valorant kholo, Spotify chalao, Shape of You play karo, "
    "mera CV dhoondo, Chrome open karo"
)
RATE = 16000
SECONDS = 5


def _save_wav(path: Path, audio: np.ndarray) -> None:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes(audio.astype(np.int16).tobytes())


def main() -> int:
    load_dotenv(ROOT / ".env")
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        print("GROQ_API_KEY is missing from .env")
        return 1

    print("Say this now: Valorant kholo")
    print(f"Recording {SECONDS} seconds from the default microphone...")
    audio = sd.rec(int(SECONDS * RATE), samplerate=RATE, channels=1, dtype="int16")
    sd.wait()
    peak = float(np.max(np.abs(audio)) / 32768.0) if audio.size else 0.0
    print(f"Recorded peak level {peak:.4f}")

    fd, name = tempfile.mkstemp(suffix=".wav", prefix="ana_groq_")
    os.close(fd)
    path = Path(name)
    try:
        _save_wav(path, audio)
        started = time.perf_counter()
        with path.open("rb") as handle:
            response = requests.post(
                URL,
                headers={"Authorization": f"Bearer {key}"},
                files={"file": ("speech.wav", handle, "audio/wav")},
                data={
                    "model": "whisper-large-v3",
                    "response_format": "json",
                    "temperature": "0",
                    "prompt": PROMPT,
                },
                timeout=60,
            )
        elapsed = time.perf_counter() - started
    finally:
        path.unlink(missing_ok=True)

    print(f"HTTP status: {response.status_code}")
    print(f"Request time: {elapsed:.2f}s")
    if response.status_code == 429:
        print("rate limit hit")
        return 1
    if response.status_code == 401:
        print("key rejected")
        return 1
    if not response.ok:
        print("Transcription failed")
        return 1

    try:
        text = str(response.json().get("text", "")).strip()
    except ValueError:
        print("Transcription failed: response was not JSON")
        return 1
    print(f"Transcript: {text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
