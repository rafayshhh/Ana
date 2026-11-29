"""Conversational turn buffer and persistent personal memory for Ana."""

from __future__ import annotations

import json
import logging
import threading
from collections import deque
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

MAX_PERSISTED_FACTS = 30
MAX_MOOD_NOTES = 15


class MemoryStore:
    """Thread-safe rolling conversation history + persisted user memories."""

    def __init__(self, path: Path, max_turns: int = 20) -> None:
        self._path = path
        self._max_turns = max(1, max_turns)
        self._lock = threading.Lock()
        self._history: deque[dict[str, str]] = deque(maxlen=self._max_turns * 2)
        self._facts: list[str] = []
        self._moods: list[dict[str, str]] = []
        self._load()

    def _load(self) -> None:
        try:
            if not self._path.is_file():
                return
            data = json.loads(self._path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return
            raw_facts = data.get("facts") or []
            if isinstance(raw_facts, list):
                self._facts = [str(f).strip() for f in raw_facts if str(f).strip()][-MAX_PERSISTED_FACTS:]
            raw_moods = data.get("moods") or []
            if isinstance(raw_moods, list):
                self._moods = [
                    {"time": str(m.get("time", "")), "emotion": str(m.get("emotion", ""))}
                    for m in raw_moods
                    if isinstance(m, dict) and m.get("emotion")
                ][-MAX_MOOD_NOTES:]
        except (OSError, json.JSONDecodeError):
            log.exception("Could not read memory file %s", self._path)

    def _save(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"facts": self._facts, "moods": self._moods}
            self._path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError:
            log.exception("Could not save memory file %s", self._path)

    def add_turn(self, role: str, text: str) -> None:
        cleaned = (text or "").strip()
        if not cleaned:
            return
        with self._lock:
            self._history.append({"role": role, "text": cleaned})

    def remember(self, note: str = "", emotion: str = "") -> None:
        cleaned_note = " ".join((note or "").split()).strip()
        cleaned_emotion = (emotion or "").strip().lower()
        changed = False
        with self._lock:
            if cleaned_note and cleaned_note not in self._facts:
                self._facts.append(cleaned_note)
                self._facts = self._facts[-MAX_PERSISTED_FACTS:]
                changed = True
            if cleaned_emotion and cleaned_emotion not in {"warm", "attentive"}:
                self._moods.append({
                    "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "emotion": cleaned_emotion,
                })
                self._moods = self._moods[-MAX_MOOD_NOTES:]
                changed = True
            if changed:
                self._save()

    def recent_turns(self) -> list[dict[str, str]]:
        with self._lock:
            return list(self._history)

    def facts(self) -> list[str]:
        with self._lock:
            return list(self._facts)

    def format_context(self) -> str:
        """Render memory & recent dialogue turns for AnaBrain's prompt."""
        with self._lock:
            parts: list[str] = []
            if self._facts:
                facts_block = "\n".join(f"- {fact}" for fact in self._facts[-12:])
                parts.append(f"What you remember about the user:\n{facts_block}")
            if self._moods:
                last_mood = self._moods[-1]
                parts.append(
                    f"Recent emotional tone: {last_mood['emotion']} ({last_mood['time']})"
                )
            if self._history:
                turns = "\n".join(
                    f"{entry['role'].capitalize()}: {entry['text']}"
                    for entry in list(self._history)[-12:]
                )
                parts.append(f"Current conversation:\n{turns}")
            return "\n\n".join(parts)

    def clear(self) -> None:
        with self._lock:
            self._history.clear()
            self._facts.clear()
            self._moods.clear()
            try:
                if self._path.exists():
                    self._path.unlink()
            except OSError:
                log.exception("Could not remove memory file %s", self._path)
