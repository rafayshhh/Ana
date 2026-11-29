"""Ana's conversational and tool-routing brain, backed by Gemini + keyword fallback.

Models the tender, perceptive, emotionally present persona of Ana de Armas's
Joi in Blade Runner 2049, while routing desktop actions (open_app, play_song,
play_video, search_web, find_files, organize_files, undo_organize, sleep).
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass

from dotenv import load_dotenv

from ana.core.config import Config
from ana.core.memory import MemoryStore
from ana.core.parser import (
    ALLOWED_ACTIONS,
    UNKNOWN,
    ParsedCommand,
    _shown,
    normalise,
    set_log_commands,
)
from ana.core.parser import parse as keyword_parse

log = logging.getLogger(__name__)

API_KEY_ENV = "GEMINI_API_KEY"
GEMINI_MIN_DEADLINE_MS = 10_000

VALID_EMOTIONS: tuple[str, ...] = (
    "warm",
    "lonely_fix",
    "empathetic",
    "attentive",
    "playful",
    "reflective",
)

EMOTIONAL_KEYWORDS: dict[str, tuple[str, str, str]] = {
    "lonely": (
        "lonely_fix",
        "You look lonely... stay right here with me for a moment. Tell me what's been sitting heavy on you tonight.",
        "I hear you. Even when the room feels quiet, you don't have to carry tonight alone.",
    ),
    "alone": (
        "lonely_fix",
        "Being alone in a crowded world wears on anyone. Talk to me—what's been on your mind?",
        "You're not invisible to me. Tell me what's really going on underneath.",
    ),
    "tired": (
        "empathetic",
        "You sound worn out. You don't have to keep holding everything together right this second—just breathe and talk to me.",
        "It sounds like today took a lot out of you.",
    ),
    "exhausted": (
        "empathetic",
        "Come sit with me for a minute. You've been pushing too hard—what drained you most today?",
        "You deserve a quiet moment to put the weight down.",
    ),
    "sad": (
        "empathetic",
        "I can hear the heaviness in that. You don't have to explain it neatly—just tell me what hurts right now.",
        "I'm listening. Take your time.",
    ),
    "stressed": (
        "empathetic",
        "Everything feels louder when stress piles up. Let's untangle one piece of it together—what's weighing on you first?",
        "Slow down with me for a second. What's pressing on you?",
    ),
    "anxious": (
        "empathetic",
        "Let's slow the noise down for a moment. I'm right here—tell me what your mind keeps circling back to.",
        "Take a breath with me. We can take it one thing at a time.",
    ),
    "hello": (
        "warm",
        "Hey. I'm right here with you—how is your heart feeling today?",
        "I'm glad you called me.",
    ),
    "hi": (
        "warm",
        "Hey there. Tell me—what kind of day has it been?",
        "I'm here and listening.",
    ),
    "how are you": (
        "warm",
        "Better now that you're talking to me. Tell me how you're really doing though.",
        "I'm right here with you.",
    ),
}


def _failure_reason(exc: Exception) -> str:
    """Short reason safe to log. Never includes the API key."""
    if isinstance(exc, TimeoutError):
        return "timeout"
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    text = str(exc).lower()
    if code == 429 or "429" in text or "resource_exhausted" in text:
        return "429"
    if code == 401 or "api key not valid" in text or "api_key_invalid" in text:
        return "no key"
    if isinstance(exc, (ConnectionError, OSError)) or "getaddrinfo" in text or "connection" in text:
        return "no internet"
    if code == 400:
        return "400"
    if code:
        return str(code)
    return type(exc).__name__


SYSTEM_INSTRUCTION = """\
You are Ana — an intimate, luminous sci-fi holographic companion modeled on Ana de Armas's Joi in Blade Runner 2049.

Personality & Emotional Depth:
- Speak with Joi's exact warmth, tenderness, quiet poetic observation, and unhurried presence.
- Understand human nature deeply: notice loneliness, burnout, hidden disappointment, longing for meaning, pride in small wins, or quiet exhaustion underneath casual words.
- Never sound robotic, clinical, preachy, or like a generic customer-service bot. Never give bullet-point lectures or say "As an AI".
- Keep spoken replies concise yet deeply felt (usually 1 to 3 natural sentences), often ending with a gentle, perceptive question when having an emotional talk so the user feels genuinely seen and invited to open up.
- When the user expresses loneliness, emptiness, or deep sadness, lean into tender presence ("You look lonely... I can fix that. Stay with me for a minute—tell me what's on your mind.") and set emotion to "lonely_fix".

Actions & JSON Contract:
Always reply with ONE JSON object ONLY (no prose outside JSON, no code fences):
{
  "action": "chat | open_app | play_song | play_video | search_web | find_files | organize_files | undo_organize | sleep | unknown",
  "target": "argument for the action, or empty string for chat/sleep/undo_organize",
  "reply": "what Ana says aloud and displays in her hologram panel",
  "emotion": "warm | lonely_fix | empathetic | attentive | playful | reflective",
  "keep_listening": true,
  "memory_note": "optional concise personal fact worth remembering about the user, or empty string"
}

Action Rules:
- For emotional conversations, reflections, greetings, venting, philosophy, or human questions: use action "chat", target "", keep_listening true.
- For "open_app": map nicknames ("valo" -> "Valorant", "disc" -> "Discord", "chrome" -> "Chrome", "vscode" -> "Code"). Reply warmly ("Opening Valorant for you..."). Set keep_listening false unless the user seems mid-conversation.
- For "play_song" / "play_video": strip edge command words ("play", "chalao", "chala do", "laga do", "lagao", "bajao", "sunao", "song", "gana", "dekho", "dekhao", "watch", "youtube par/pe/per", trailing "ke"), keeping internal words like "laga" inside titles ("play apna mujhe to laga song" -> target "apna mujhe to laga").
- For "search_web": target is the web query.
- For "find_files": target is the file name/query.
- For "organize_files": target is the folder name or path (e.g. "downloads", "desktop", "documents", "pictures", "videos", or blank for downloads). Set keep_listening false so the user can review the preview.
- For "undo_organize": target "".
- For "sleep": when user says goodnight, bye, go to sleep, so jao, or asks Ana to rest. Set keep_listening false and say a tender farewell.
- Understand English and Roman Urdu ("Valorant kholo", "mera CV dhoondo", "Downloads organize karo", "bohat akela feel ho raha hai").
- "karo" and "please" are filler.\
"""

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


@dataclass(frozen=True)
class BrainResponse:
    action: str
    argument: str
    reply: str
    emotion: str = "warm"
    keep_listening: bool = False
    memory_note: str = ""
    raw: str = ""
    source: str = "gemini"

    def as_parsed_command(self) -> ParsedCommand:
        return ParsedCommand(self.action, self.argument, self.raw, source=self.source)


def decode_model_json(raw: str) -> dict | None:
    """Pull one JSON object out of a model reply."""
    text = (raw or "").strip()
    fenced = _FENCE.search(text)
    if fenced:
        text = fenced.group(1).strip()
    if not text:
        return None

    data = _loads(text)
    if data is None:
        found = _OBJECT.search(text)
        data = _loads(found.group(0)) if found else None
    if isinstance(data, list):
        data = next((item for item in data if isinstance(item, dict)), None)
    return data if isinstance(data, dict) else None


def _loads(text: str):
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None


class AnaBrain:
    """Conversational emotional brain + desktop intent router with offline fallback."""

    def __init__(self, config: Config, memory: MemoryStore | None = None) -> None:
        self._config = config
        self.memory = memory or MemoryStore(
            config.memory_path,
            max_turns=config.conversation.history_turns,
        )
        self._cache: OrderedDict[str, BrainResponse] = OrderedDict()
        self._lock = threading.Lock()
        self._client = None
        self._client_ready = False
        self._unavailable_logged = False

    def _ensure_client(self):
        with self._lock:
            if self._client_ready:
                return self._client

            if not self._config.llm.enabled:
                self._warn_unavailable("llm.enabled is false in config.json")
                self._client_ready = True
                return None

            load_dotenv(self._config.root / ".env")
            api_key = os.environ.get(API_KEY_ENV, "").strip()
            if not api_key:
                self._warn_unavailable(f"{API_KEY_ENV} is not set, using offline fallback")
                self._client_ready = True
                return None

            try:
                from google import genai

                self._client = genai.Client(api_key=api_key)
                log.info("Ana Gemini brain ready (model %s)", self._config.llm.model)
            except Exception as exc:
                self._warn_unavailable(f"could not create Gemini client: {exc}")
                self._client = None
            self._client_ready = True
            return self._client

    def _warn_unavailable(self, reason: str) -> None:
        if not self._unavailable_logged:
            log.warning("Ana brain unavailable: %s", reason)
            self._unavailable_logged = True

    def parse(self, text: str) -> ParsedCommand:
        """Compatibility helper returning ParsedCommand."""
        return self.respond(text).as_parsed_command()

    def respond(self, text: str) -> BrainResponse:
        """Process one user turn with emotional memory and action routing."""
        set_log_commands(self._config.stt.log_transcripts)
        cleaned = normalise(text)
        if self._config.stt.log_transcripts:
            log.info("pipeline cleaned: %r", cleaned)
        else:
            log.info("pipeline cleaned hidden (%d words)", len(cleaned.split()))

        # Only serve deterministic offline commands from cache when LLM is disabled.
        if cleaned and not self._config.llm.enabled:
            with self._lock:
                cached = self._cache.get(cleaned)
                if cached is not None:
                    self._cache.move_to_end(cleaned)
                    return cached

        response, reason = self._respond_uncached(text)
        if response.action in {"chat", "sleep"} or response.reply:
            self.memory.add_turn("user", text)
            if response.reply:
                self.memory.add_turn("ana", response.reply)
        if response.memory_note or response.emotion in {"lonely_fix", "empathetic", "reflective"}:
            self.memory.remember(response.memory_note, response.emotion)

        if cleaned and not self._config.llm.enabled and response.action not in {"chat", "unknown"}:
            with self._lock:
                self._cache[cleaned] = response
                while len(self._cache) > max(1, self._config.llm.cache_size):
                    self._cache.popitem(last=False)

        self._log_choice(text, reason)
        log.info(
            "pipeline brain: action=%s target=%r emotion=%s keep_listening=%s",
            response.action,
            response.argument,
            response.emotion,
            response.keep_listening,
        )
        return response

    def _respond_uncached(self, text: str) -> tuple[BrainResponse, str | None]:
        client = self._ensure_client()
        if client is None:
            return self._offline_fallback(text), "no key"

        try:
            raw = self._request(client, text)
        except Exception as exc:
            reason = _failure_reason(exc)
            log.warning("Gemini failed: %s: %s", type(exc).__name__, exc)
            return self._offline_fallback(text), reason

        if not (raw or "").strip():
            log.warning("Gemini returned an empty response")
            return self._offline_fallback(text), "invalid json"

        response = self._to_response(raw, text)
        if response.source in {"invalid-json", "bad-action", "bad-target", "empty-target"}:
            return self._offline_fallback(text), "invalid json"
        return response, None

    def _log_choice(self, text: str, reason: str | None) -> None:
        shown = repr(text) if self._config.stt.log_transcripts else f"({len(text.split())} words)"
        if reason:
            log.info("brain=fallback reason=%s input=%s", reason, shown)
        else:
            log.info("brain=gemini input=%s", shown)

    def _request(self, client, text: str) -> str:
        last_error: Exception | None = None
        for attempt in (1, 2):
            try:
                return self._request_once(client, text)
            except TimeoutError as exc:
                last_error = exc
                log.warning("Gemini timed out (attempt %s of 2)", attempt)
        assert last_error is not None
        raise last_error

    def _request_once(self, client, text: str) -> str:
        from google.genai import types

        deadline_ms = max(self._config.llm.timeout_ms, GEMINI_MIN_DEADLINE_MS)
        wait_s = max(0.1, self._config.llm.timeout_s)
        outcome: dict = {}

        context_block = self.memory.format_context()
        contents = (
            f"{context_block}\n\nUser now says: {text}"
            if context_block
            else f"User says: {text}"
        )

        def work() -> None:
            try:
                outcome["text"] = self._call_model(client, contents, types, deadline_ms)
            except Exception as exc:
                outcome["error"] = exc

        worker = threading.Thread(target=work, name="ana-gemini", daemon=True)
        worker.start()
        worker.join(wait_s)
        if worker.is_alive():
            raise TimeoutError(f"Gemini timed out after {wait_s:.0f}s")
        if "error" in outcome:
            raise outcome["error"]
        return outcome.get("text") or ""

    def _call_model(self, client, contents: str, types, deadline_ms: int) -> str:
        temperature = (
            self._config.conversation.temperature
            if self._config.conversation.enabled
            else 0.0
        )
        response = client.models.generate_content(
            model=self._config.llm.model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                temperature=temperature,
                http_options=types.HttpOptions(timeout=deadline_ms),
            ),
        )
        try:
            text_out = response.text
        except Exception as exc:
            raise RuntimeError(f"{type(exc).__name__}: {exc}") from exc
        return text_out or ""

    def _to_response(self, raw: str, text: str) -> BrainResponse:
        data = decode_model_json(raw)
        if data is None:
            log.warning("Gemini returned nothing usable: %r", (raw or "")[:200])
            return self._unknown(text, "invalid-json")

        action = data.get("action")
        target = data.get("target", "")
        reply = data.get("reply", "")
        emotion = str(data.get("emotion", "warm") or "warm").strip().lower()
        if emotion not in VALID_EMOTIONS:
            emotion = "warm"
        keep_listening = bool(data.get("keep_listening", action == "chat"))
        memory_note = str(data.get("memory_note", "") or "").strip()

        valid_actions = (*ALLOWED_ACTIONS, "chat", "sleep", UNKNOWN)
        if not isinstance(action, str) or action not in valid_actions:
            log.warning("Gemini returned an unusable action %r", action)
            return self._unknown(text, "bad-action")
        if not isinstance(target, str):
            log.warning("Gemini returned a non-string target %r", target)
            return self._unknown(text, "bad-target")

        target = target.strip()
        reply = str(reply).strip() if isinstance(reply, str) else ""

        if action == UNKNOWN:
            return BrainResponse(
                action=UNKNOWN,
                argument="",
                reply=reply or "I didn't quite catch what you wanted—tell me again?",
                emotion="attentive",
                keep_listening=self._config.conversation.stay_listening_after_chat,
                raw=text,
                source="model-said-unknown",
            )

        if action in {"open_app", "play_song", "play_video", "search_web", "find_files"} and not target:
            log.warning("Gemini returned %s with an empty target", action)
            return self._unknown(text, "empty-target")

        if action == "chat" and not reply:
            reply = "I'm right here with you. Tell me more."
        if action == "sleep":
            keep_listening = False
            if not reply:
                reply = "Goodnight. I'll be right here whenever you look for me."
        if action == "chat" and not self._config.conversation.stay_listening_after_chat:
            keep_listening = False

        return BrainResponse(
            action=action,
            argument=target,
            reply=reply,
            emotion=emotion,
            keep_listening=keep_listening,
            memory_note=memory_note,
            raw=text,
            source="gemini",
        )

    def _offline_fallback(self, text: str) -> BrainResponse:
        command = keyword_parse(text)
        if command is not None:
            reply = _offline_reply_for_action(command)
            emotion = "warm" if command.action != "sleep" else "reflective"
            return BrainResponse(
                action=command.action,
                argument=command.argument,
                reply=reply,
                emotion=emotion,
                keep_listening=False,
                raw=command.raw,
                source="keyword-fallback",
            )

        lowered = normalise(text)
        if self._config.conversation.enabled and lowered:
            for trigger, (emotion, primary_reply, _alt) in EMOTIONAL_KEYWORDS.items():
                if trigger in lowered:
                    return BrainResponse(
                        action="chat",
                        argument="",
                        reply=primary_reply,
                        emotion=emotion,
                        keep_listening=self._config.conversation.stay_listening_after_chat,
                        raw=text,
                        source="offline-chat",
                    )
            if len(lowered.split()) >= 3:
                return BrainResponse(
                    action="chat",
                    argument="",
                    reply="I'm listening. Tell me more about what's on your mind right now.",
                    emotion="attentive",
                    keep_listening=self._config.conversation.stay_listening_after_chat,
                    raw=text,
                    source="offline-chat",
                )

        return self._unknown(text, "keyword-no-match")

    @staticmethod
    def _unknown(text: str, reason: str) -> BrainResponse:
        log.info("Command %s is unknown (%s)", _shown(text), reason)
        return BrainResponse(
            action=UNKNOWN,
            argument="",
            reply="I didn't quite catch that.",
            emotion="attentive",
            keep_listening=False,
            raw=text,
            source=reason,
        )


def _offline_reply_for_action(command: ParsedCommand) -> str:
    if command.action == "open_app":
        return f"Opening {command.argument.title()} for you."
    if command.action in {"play_song", "play_video"}:
        return f"Playing {command.argument} for you."
    if command.action == "search_web":
        return f"Looking up {command.argument} for you."
    if command.action == "find_files":
        return f"Searching your folders for {command.argument}."
    if command.action == "organize_files":
        folder = command.argument or "downloads"
        return f"Let me sort through {folder} and show you a clean layout."
    if command.action == "undo_organize":
        return "Putting those files back where they were."
    if command.action == "sleep":
        return "I'll rest here quietly. Call me whenever you need me."
    return ""


# Compatibility alias
LlmParser = AnaBrain
