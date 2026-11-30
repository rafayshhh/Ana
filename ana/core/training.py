"""Self-training engine: learns from daily user context and public Reddit relationship threads."""

from __future__ import annotations

import json
import logging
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

    def record_lesson(self, topic: str, lesson: str) -> None:
        """Store a distilled situational lesson from conversation or training."""
        clean_lesson = " ".join((lesson or "").split()).strip()
        if not clean_lesson:
            return
        with self._lock:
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

    def relevant_lessons(self, text: str, limit: int = 3) -> list[str]:
        """Return up to `limit` cached lessons matching words in `text`."""
        words = {w.lower() for w in (text or "").split() if len(w) > 3}
        with self._lock:
            if not self._situations:
                return []
            scored: list[tuple[int, str]] = []
            for item in self._situations:
                blob = f"{item.get('topic', '')} {item.get('title', '')} {item.get('insight', '')}".lower()
                hits = sum(1 for w in words if w in blob)
                summary = f"[r/{item.get('subreddit', 'life')}] {item.get('title', '')}: {item.get('insight', '')[:160]}"
                scored.append((hits, summary))
            scored.sort(key=lambda pair: pair[0], reverse=True)
            return [summary for _, summary in scored[:limit]]
