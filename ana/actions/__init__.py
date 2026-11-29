"""Action registry for Ana."""

from __future__ import annotations

import logging

from ana.actions import find_files, open_app, organize_files, play_song, search_web
from ana.actions.base import ActionContext, ActionFn, ActionResult

log = logging.getLogger(__name__)

REGISTRY: dict[str, ActionFn] = {
    "open_app": open_app.run,
    "play_song": play_song.run,
    "play_video": play_song.run,
    "search_web": search_web.run,
    "find_files": find_files.run,
    "organize_files": organize_files.run,
    "undo_organize": organize_files.run_undo,
}

__all__ = ["REGISTRY", "ActionContext", "ActionResult", "available", "run_action"]


def available() -> list[str]:
    return sorted(REGISTRY)


def run_action(name: str, argument: str, ctx: ActionContext) -> ActionResult:
    """Run a registered action, turning any failure into a reportable result."""
    action = REGISTRY.get(name)
    if action is None:
        log.error("Unknown action %r", name)
        return ActionResult.failure(f"I don't know how to {name.replace('_', ' ')}")

    try:
        return action(argument, ctx)
    except Exception:
        log.exception("Action %s failed for argument %r", name, argument)
        return ActionResult.failure("That didn't work, check logs/ana.log")
