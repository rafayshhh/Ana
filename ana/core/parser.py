"""Keyword command parser for Ana.

Maps spoken/typed phrases onto registered action names. Deliberately simple:
the first matching prefix wins, so longer phrases are listed before shorter
ones that would otherwise swallow them ("find file" before "find").
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

log = logging.getLogger(__name__)

# (action name, prefix phrases) in priority order.
PHRASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("undo_organize", ("undo organize", "undo file organization", "undo last organize", "revert organize")),
    ("organize_files", ("organize files in", "organize the", "organize my", "organize folder", "organize", "sort files in", "sort my", "clean up")),
    ("train_situations", ("train yourself on", "train on reddit", "learn about relationships", "study breakups")),
    ("delete_file", ("delete file", "delete the file", "remove file", "trash file", "delete")),
    ("rename_file", ("rename file", "rename the file", "rename")),
    ("read_file", ("read file", "read the file", "show contents of", "read")),
    ("browser_open", ("open website", "go to", "browse to", "visit")),
    ("find_files", ("find file", "find files", "find the file", "locate file", "locate")),
    ("open_app", ("open", "launch", "start", "run")),
    ("search_web", ("search the web for", "search for", "search", "google", "look up")),
    ("find_files", ("find",)),
)

_SLEEP_PHRASES = {
    "sleep",
    "go to sleep",
    "goodnight",
    "good night",
    "bye",
    "goodbye",
    "so jao",
    "sojao",
    "that is all",
    "thats all",
    "that s all",
}

# Removed only when they sit at the very start or the very end.
_PLAY_EDGE_WORDS = {"play", "chalao", "lagao", "bajao", "sunao", "song", "gana", "dekho", "dekhao", "watch"}
_PLAY_EDGE_PAIRS = (("chala", "do"), ("laga", "do"), ("youtube", "par"), ("youtube", "pe"), ("youtube", "per"))
# These stay inside the title. Their presence still means "play this".
_PLAY_MARKERS = {"ep", "episode", "drama", "video", "dekho", "dekhao", "watch"}

_PUNCT = re.compile(r"[^\w\s./-]+")
_LEADING = {"hey", "ok", "okay", "yo", "hi", "hello", "please", "ana", "anna"}
_TRAILING_FILLER = {"karo", "please"}
# Verb-final commands: "Valorant kholo", "Chrome open karo", "Downloads organize karo".
_TRAILING_VERBS = {
    "kholo": "open_app",
    "open": "open_app",
    "launch": "open_app",
    "start": "open_app",
    "run": "open_app",
    "dhoondo": "search",
    "search": "search_web",
    "find": "find_files",
    "organize": "organize_files",
    "sort": "organize_files",
}
_FILE_WORDS = {"cv", "file", "pdf", "doc", "docx", "resume", "folder", "document"}
_log_text = True


UNKNOWN = "unknown"

# Actions the parser and brain are allowed to produce, plus UNKNOWN.
ALLOWED_ACTIONS: tuple[str, ...] = (
    "open_app",
    "play_song",
    "play_video",
    "search_web",
    "browser_open",
    "find_files",
    "read_file",
    "rename_file",
    "delete_file",
    "organize_files",
    "undo_organize",
    "train_situations",
)


@dataclass(frozen=True)
class ParsedCommand:
    action: str
    argument: str
    raw: str
    source: str = "keyword"


def set_log_commands(enabled: bool) -> None:
    """Hide the command text in logs when stt.log_transcripts is false."""
    global _log_text
    _log_text = enabled


def _shown(text: str) -> str:
    if _log_text:
        return repr(text)
    return f"({len(text.split())} words)"


def normalise(text: str) -> str:
    """Lowercase, drop punctuation, and strip a leading wake word or filler."""
    cleaned = _PUNCT.sub(" ", (text or "").lower())
    tokens = [token.strip("._/-") for token in cleaned.split()]
    tokens = [token for token in tokens if token]
    while tokens and tokens[0] in _LEADING:
        tokens.pop(0)
    while tokens:
        if tokens[-1] in _TRAILING_FILLER:
            tokens.pop()
        elif len(tokens) >= 2 and tokens[-2] == "for" and tokens[-1] == "me":
            tokens = tokens[:-2]
        else:
            break
    return " ".join(tokens)


def parse(text: str) -> ParsedCommand | None:
    """Return the action to run, or None if nothing matched."""
    cleaned = normalise(text)
    if not cleaned:
        return None

    if cleaned in _SLEEP_PHRASES or cleaned.removesuffix(" ana").strip() in _SLEEP_PHRASES:
        return ParsedCommand("sleep", "", cleaned)

    lowered = cleaned
    for action, prefixes in PHRASES:
        for prefix in prefixes:
            if lowered == prefix:
                if action == "organize_files":
                    return ParsedCommand("organize_files", "downloads", cleaned)
                if action == "undo_organize":
                    return ParsedCommand("undo_organize", "", cleaned)
                if action == "train_situations":
                    return ParsedCommand("train_situations", "", cleaned)
                continue
            if lowered.startswith(prefix + " "):
                argument = cleaned[len(prefix) :].strip()
                if action == "organize_files" and argument.startswith("my "):
                    argument = argument[3:].strip()
                log.info("Parsed %s as %s(%s)", _shown(text), action, _shown(argument))
                return ParsedCommand(action, argument, cleaned)

    played = _parse_play(cleaned)
    if played is not None:
        log.info("Parsed %s as %s(%s)", _shown(text), played.action, _shown(played.argument))
        return played

    trailing = _parse_trailing_verb(cleaned)
    if trailing is not None:
        log.info("Parsed %s as %s(%s)", _shown(text), trailing.action, _shown(trailing.argument))
        return trailing

    log.info("No action matched %s", _shown(text))
    return None


def _parse_play(cleaned: str) -> ParsedCommand | None:
    """Play, chalao, and episode words. Command words come off the edges only."""
    tokens = cleaned.split()
    if not tokens:
        return None
    if tokens[0] in {
        "open",
        "launch",
        "start",
        "run",
        "search",
        "find",
        "google",
        "kholo",
        "dhoondo",
        "organize",
        "sort",
    }:
        return None

    explained = False
    changed = True
    while tokens and changed:
        changed = False
        if len(tokens) >= 2 and tuple(tokens[:2]) in _PLAY_EDGE_PAIRS:
            tokens = tokens[2:]
            explained = True
            changed = True
            continue
        if len(tokens) >= 2 and tuple(tokens[-2:]) in _PLAY_EDGE_PAIRS:
            tokens = tokens[:-2]
            explained = True
            changed = True
            continue
        if tokens[0] in _PLAY_EDGE_WORDS:
            tokens = tokens[1:]
            explained = True
            changed = True
            continue
        if tokens[-1] in _PLAY_EDGE_WORDS:
            tokens = tokens[:-1]
            explained = True
            changed = True
            continue
        if tokens[-1] == "ke":
            tokens = tokens[:-1]
            changed = True
            continue
        if tokens[-1] == "laga" and not explained:
            tokens = tokens[:-1]
            explained = True
            changed = True
            continue
        if tokens[0] == "laga" and not explained:
            tokens = tokens[1:]
            explained = True
            changed = True
            continue

    target = " ".join(tokens).strip()
    if not target:
        return None
    markers = _PLAY_MARKERS.intersection(tokens)
    if not explained and not markers:
        return None
    action = "play_video" if markers else "play_song"
    return ParsedCommand(action, target, cleaned)


def _parse_trailing_verb(cleaned: str) -> ParsedCommand | None:
    """Match 'Valorant kholo', 'mera CV dhoondo', and 'Downloads organize karo'."""
    tokens = cleaned.split()
    if len(tokens) < 2:
        return None
    verb = tokens[-1]
    kind = _TRAILING_VERBS.get(verb)
    if kind is None:
        return None
    argument_tokens = tokens[:-1]
    if kind == "search":
        kind = "find_files" if any(token in _FILE_WORDS for token in argument_tokens) else "search_web"
    if argument_tokens and argument_tokens[0] in {"mera", "meri", "my"}:
        argument_tokens = argument_tokens[1:]
    argument = " ".join(argument_tokens).strip()
    if not argument:
        return None
    return ParsedCommand(kind, argument, cleaned)
