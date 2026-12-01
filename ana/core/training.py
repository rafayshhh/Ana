"""Self-training engine: learns from daily user context and public Reddit relationship threads."""

from __future__ import annotations

import json
import logging
import re
import threading
from datetime import datetime
from pathlib import Path

import requests

log = logging.getLogger(__name__)

DEFAULT_SUBREDDITS: tuple[str, ...] = (
    "relationships",
    "breakups",
    "relationship_advice",
    "dating_advice",
)

_RELATIONSHIP_SUBREDDITS: frozenset[str] = frozenset(DEFAULT_SUBREDDITS)
_RELATIONSHIP_INTENT_RE = re.compile(
    r"\b("
    r"relationship|relationships|breakup|breakups|break up|broke up|"
    r"girlfriend|boyfriend|gf|bf|dating|date|heartbreak|heartbroken|"
    r"crush|love life|marriage|divorce|cheating|text my ex|"
    r"ex girlfriend|ex boyfriend|my ex|miss her|miss him"
    r")\b",
    re.IGNORECASE,
)


def is_relationship_query(text: str) -> bool:
    """Return True only when the user explicitly brings up a relationship or breakup."""
    return bool(_RELATIONSHIP_INTENT_RE.search(text or ""))

BR2049_SUBREDDITS: tuple[str, ...] = (
    "bladerunner",
    "movies",
    "cyberpunk",
    "scifi",
)

_USER_AGENT = "AnaCompanion/1.0 (personal emotional intelligence research)"
_MAX_SITUATIONS = 40


class SituationTrainer:
    """Fetches and caches real-world relationship/breakup patterns for Ana."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._situations: list[dict[str, str]] = []
        self._load()

    def _load(self) -> None:
        try:
            if not self._path.is_file():
                return
            data = json.loads(self._path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                self._situations = [
                    item for item in data[-_MAX_SITUATIONS:] if isinstance(item, dict)
                ]
        except (OSError, json.JSONDecodeError):
            log.warning("Could not load learned situations from %s", self._path)

    def _save(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(
                json.dumps(self._situations[-_MAX_SITUATIONS:], indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            log.warning("Could not save learned situations to %s", self._path)

    def train_from_reddit(
        self,
        topic: str = "breakup honesty boundaries",
        subreddits: tuple[str, ...] = DEFAULT_SUBREDDITS,
        limit_per_sub: int = 3,
    ) -> list[dict[str, str]]:
        """Fetch public Reddit relationship/breakup threads and distill lessons."""
        query = (topic or "breakup honesty").strip()
        collected: list[dict[str, str]] = []

        for sub in subreddits:
            url = f"https://www.reddit.com/r/{sub}/search.json"
            params = {
                "q": query,
                "restrict_sr": "1",
                "sort": "top",
                "t": "year",
                "limit": str(limit_per_sub),
            }
            try:
                resp = requests.get(
                    url,
                    params=params,
                    headers={"User-Agent": _USER_AGENT},
                    timeout=(4, 8),
                )
                if resp.status_code != 200:
                    continue
                children = (
                    resp.json().get("data", {}).get("children", [])
                )
                for child in children:
                    post = child.get("data", {}) if isinstance(child, dict) else {}
                    title = str(post.get("title", "")).strip()
                    selftext = str(post.get("selftext", "")).strip()
                    if not title:
                        continue
                    snippet = " ".join(selftext.split())[:320]
                    collected.append(
                        {
                            "subreddit": sub,
                            "topic": query,
                            "title": title[:160],
                            "insight": snippet or title[:160],
                            "learned_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                        }
                    )
            except (requests.RequestException, ValueError, KeyError) as exc:
                log.debug("Reddit training fetch skipped for r/%s: %s", sub, type(exc).__name__)

        if collected:
            with self._lock:
                existing_titles = {item.get("title", "") for item in self._situations}
                for item in collected:
                    if item["title"] not in existing_titles:
                        self._situations.append(item)
                        existing_titles.add(item["title"])
                self._situations = self._situations[-_MAX_SITUATIONS:]
                self._save()
        return collected

    def train_blade_runner_2049(self, limit_per_sub: int = 3) -> list[dict[str, str]]:
        """Fetch top Reddit posts & analyses on Blade Runner 2049 and Joi."""
        collected: list[dict[str, str]] = []
        for query in ("Blade Runner 2049 Joi", "Joi Ana de Armas K"):
            items = self.train_from_reddit(
                topic=query,
                subreddits=BR2049_SUBREDDITS,
                limit_per_sub=limit_per_sub,
            )
            collected.extend(items)
        return collected

    def record_lesson(self, topic: str, lesson: str) -> None:
        """Store a distilled situational lesson from conversation or training."""
        clean_lesson = " ".join((lesson or "").split()).strip()
        if not clean_lesson:
            return
        with self._lock:
            existing = {item.get("insight", "") for item in self._situations}
            if clean_lesson[:320] in existing:
                return
            self._situations.append(
                {
                    "subreddit": "self_reflection",
                    "topic": (topic or "general").strip()[:80],
                    "title": clean_lesson[:120],
                    "insight": clean_lesson[:320],
                    "learned_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                }
            )
            self._situations = self._situations[-_MAX_SITUATIONS:]
            self._save()

    def train_from_history(
        self,
        turns: list[dict[str, str]],
        facts: list[str] | None = None,
        patterns: list[str] | None = None,
    ) -> int:
        """Distill recurring user preferences, tone, and topics from past chats."""
        if not turns:
            return 0
        user_lines = [t["text"].strip() for t in turns if t.get("role") == "user" and t.get("text")]
        if len(user_lines) < 2:
            return 0

        added = 0
        # 1. Capture communication style (concise vs expressive, Hinglish/Urdu mix, late-night)
        avg_words = sum(len(line.split()) for line in user_lines) / len(user_lines)
        style_note = (
            "User tends to speak in short, direct bursts—keep replies crisp and perceptive."
            if avg_words <= 6
            else "User opens up in longer thoughts—match with unhurried, attentive depth."
        )
        if self._add_unique("past_chat_style", "communication cadence", style_note):
            added += 1

        # 2. Capture recurring themes from recent user turns
        hinglish_markers = {"karo", "kholo", "chalao", "yaar", "bhai", "kya", "nahi", "haan", "hoon"}
        if any(
            w in " ".join(user_lines).lower().split() for w in hinglish_markers
        ) and self._add_unique(
            "past_chat_lang",
            "bilingual flow",
            "User mixes Roman Urdu / Hinglish naturally—understand seamlessly and mirror warmth.",
        ):
            added += 1

        # 3. Distill persisted facts and behavioral patterns as active conversational lessons
        for fact in (facts or [])[-4:]:
            if self._add_unique("past_chat_memory", "user context", f"Remembered context: {fact}"):
                added += 1
        for pat in (patterns or [])[-4:]:
            if self._add_unique("past_chat_pattern", "user habit", f"Observed pattern: {pat}"):
                added += 1

        return added

    def _add_unique(self, source: str, topic: str, insight: str) -> bool:
        clean = " ".join((insight or "").split()).strip()[:320]
        if not clean:
            return False
        with self._lock:
            if any(item.get("insight", "") == clean for item in self._situations):
                return False
            self._situations.append(
                {
                    "subreddit": source,
                    "topic": topic[:80],
                    "title": clean[:120],
                    "insight": clean,
                    "learned_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                }
            )
            self._situations = self._situations[-_MAX_SITUATIONS:]
            self._save()
            return True

    def all_lessons(self) -> list[dict[str, str]]:
        """Return a copy of all learned situations and self-trained insights."""
        with self._lock:
            return list(self._situations)

    def relevant_lessons(self, text: str, limit: int = 3) -> list[str]:
        """Return up to `limit` cached lessons matching `text`.

        Relationship/breakup lessons are strictly opt-in: they are NEVER
        injected unless the user explicitly talks about a relationship or
        asks for advice about one.
        """
        allow_relationship = is_relationship_query(text)
        words = {w.lower().strip(".,!?\"'") for w in (text or "").split() if len(w.strip(".,!?\"'")) > 3}
        with self._lock:
            if not self._situations:
                return []
            scored: list[tuple[int, str]] = []
            for item in self._situations:
                sub = str(item.get("subreddit", "")).lower()
                topic = str(item.get("topic", "")).lower()
                is_rel_item = (
                    sub in _RELATIONSHIP_SUBREDDITS
                    or "breakup" in topic
                    or "relationship" in topic
                )
                if is_rel_item and not allow_relationship:
                    continue
                blob = f"{topic} {item.get('title', '')} {item.get('insight', '')}".lower()
                hits = sum(1 for w in words if w in blob)
                if hits <= 0 and not (is_rel_item and allow_relationship):
                    continue
                summary = f"[r/{item.get('subreddit', 'life')}] {item.get('title', '')}: {item.get('insight', '')[:160]}"
                scored.append((hits, summary))
            scored.sort(key=lambda pair: pair[0], reverse=True)
            return [summary for _, summary in scored[:limit]]
