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
    ("undo_action", ("undo last action", "undo that", "revert last action")),
    ("search_past_conversations", ("search past conversations for", "search past conversations", "what did we talk about", "remember when we talked about")),
    ("open_dashboard", ("open dashboard", "open the dashboard", "show dashboard", "open my dashboard", "dashboard")),
    ("take_screenshot", ("take a screenshot named", "take screenshot named", "take a screenshot", "take screenshot", "capture screen", "screenshot")),
    ("look_at_screen", ("what is on my screen", "whats on my screen", "look at my screen", "check my screen", "read my screen")),
    ("lookout_watch", ("tell me when", "watch my screen for", "stop watching")),
    ("read_clipboard", ("read clipboard", "what did i copy", "explain what i copied", "check clipboard")),
    ("media_control", ("what song is playing", "whats playing", "now playing", "pause music", "resume music", "next track", "previous track", "skip song")),
    ("draw_screen", ("draw on screen", "clear screen ink", "erase ink", "draw")),
    ("system_specs", ("system specs", "pc specs", "storage health", "disk health", "cpu temperature", "gpu temperature", "check temperature", "hardware specs")),
    ("system_status", ("system status", "check system status", "pc status", "check ram", "check cpu", "what is my ip", "whats my ip")),
    ("read_metadata", ("read metadata of", "check metadata of", "show metadata of", "metadata of", "read metadata")),
    ("delete_metadata", ("delete metadata of", "strip metadata from", "remove metadata from", "clean metadata of", "delete metadata")),
    ("forensic_inspect", ("forensic inspect", "forensics on", "check file hash", "inspect file forensics", "network forensics")),
    ("create_folder", ("create folder", "make folder", "new folder", "create directory")),
    ("remove_background", ("remove background of", "remove background from", "remove bg of", "remove background")),
    ("convert_file", ("convert file", "convert")),
    ("copy_text", ("copy this", "copy text", "copy")),
    ("paste_text", ("paste this", "paste text", "paste")),
    ("browser_automate", ("in browser", "automate browser", "use browser to")),
    ("start_dictation", ("you write for me", "write for me", "start writing for me", "start dictation", "type for me")),
    ("stop_dictation", ("stop writing", "stop dictation", "stop typing")),
    ("open_terminal", ("open terminal in", "open powershell in", "open terminal", "open powershell")),
    ("open_vscode", ("open in vscode", "open in vs code", "open in code", "open vscode", "open vs code")),
    ("open_folder", ("open folder", "open directory", "open the folder", "open my folder", "open downloads", "open desktop", "open documents", "open pictures", "open screenshots", "open videos")),
    ("organize_files", ("organize files in", "organize the", "organize my", "organize folder", "organize", "arrange files in", "arrange the", "arrange my", "arrange folder", "arrange", "sort files in", "sort my", "clean up")),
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
_LEADING = {"hey", "ok", "okay", "yo", "hi", "hello", "please", "ana", "anna", "plz", "pls", "zara"}
_LEADING_WRAPPERS: tuple[tuple[str, ...], ...] = (
    ("please", "can", "you", "just"),
    ("please", "could", "you", "just"),
    ("please", "would", "you", "just"),
    ("can", "you", "please", "just"),
    ("could", "you", "please", "just"),
    ("can", "you", "just"),
    ("could", "you", "just"),
    ("would", "you", "just"),
    ("will", "you", "just"),
    ("can", "you", "please"),
    ("could", "you", "please"),
    ("would", "you", "please"),
    ("will", "you", "please"),
    ("please", "can", "you"),
    ("please", "could", "you"),
    ("please", "would", "you"),
    ("i", "want", "you", "to"),
    ("i", "need", "you", "to"),
    ("go", "ahead", "and"),
    ("can", "you"),
    ("could", "you"),
    ("would", "you"),
    ("will", "you"),
    ("can", "u"),
    ("could", "u"),
    ("kya", "tum"),
)
_COMMAND_VERBS = {
    "open",
    "launch",
    "start",
    "run",
    "play",
    "search",
    "find",
    "google",
    "delete",
    "remove",
    "rename",
    "read",
    "organize",
    "arrange",
    "sort",
    "visit",
    "go",
    "browse",
    "locate",
    "undo",
}
_TRAILING_FILLER = {"karo", "please", "plz", "pls"}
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
    "arrange": "organize_files",
    "sort": "organize_files",
}
_FILE_WORDS = {"cv", "file", "pdf", "doc", "docx", "resume", "folder", "document"}
_log_text = True


UNKNOWN = "unknown"

# Actions the parser and brain are allowed to produce, plus UNKNOWN.
ALLOWED_ACTIONS: tuple[str, ...] = (
    "open_app",
    "open_folder",
    "take_screenshot",
    "look_at_screen",
    "lookout_watch",
    "read_clipboard",
    "draw_screen",
    "open_vscode",
    "open_terminal",
    "system_status",
    "system_specs",
    "read_metadata",
    "delete_metadata",
    "forensic_inspect",
    "create_folder",
    "remove_background",
    "convert_file",
    "copy_text",
    "paste_text",
    "browser_automate",
    "start_dictation",
    "stop_dictation",
    "open_dashboard",
    "play_song",
    "play_video",
    "media_control",
    "search_web",
    "browser_open",
    "find_files",
    "read_file",
    "rename_file",
    "delete_file",
    "organize_files",
    "undo_organize",
    "undo_action",
    "search_past_conversations",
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
    """Lowercase, drop punctuation, and strip wake words, polite wrappers, or trailing filler."""
    cleaned = _PUNCT.sub(" ", (text or "").lower())
    tokens = [token.strip("._/-") for token in cleaned.split()]
    tokens = [token for token in tokens if token]

    changed = True
    while changed and tokens:
        changed = False
        while tokens and tokens[0] in _LEADING:
            tokens.pop(0)
            changed = True
        for wrapper in _LEADING_WRAPPERS:
            n = len(wrapper)
            if len(tokens) > n and tuple(tokens[:n]) == wrapper:
                tokens = tokens[n:]
                changed = True
                break
        if len(tokens) > 1 and tokens[0] == "just" and tokens[1] in _COMMAND_VERBS:
            tokens.pop(0)
            changed = True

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
    if lowered.endswith((" in vscode", " in vs code", " in code")) and lowered.startswith("open "):
        target = lowered[5:].rsplit(" in ", 1)[0].strip()
        if target:
            return ParsedCommand("open_vscode", target, cleaned)

    for action, prefixes in PHRASES:
        for prefix in prefixes:
            if lowered == prefix:
                if action == "organize_files":
                    return ParsedCommand("organize_files", "downloads", cleaned)
                if action in {"undo_organize", "undo_action", "search_past_conversations", "train_situations", "take_screenshot", "look_at_screen", "lookout_watch", "read_clipboard", "media_control", "draw_screen", "open_vscode", "open_terminal", "system_status", "system_specs", "forensic_inspect", "paste_text", "start_dictation", "stop_dictation"}:
                    return ParsedCommand(action, "", cleaned)
                if action == "open_folder" and prefix.startswith("open "):
                    folder_name = prefix[5:].strip()
                    if folder_name not in {"folder", "directory"}:
                        return ParsedCommand("open_folder", folder_name, cleaned)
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
