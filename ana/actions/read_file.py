"""Read and preview a local text/code/document file on request."""

from __future__ import annotations

import logging
from pathlib import Path

from ana.actions import find_files
from ana.actions.base import ActionContext, ActionResult
from ana.core.config import expand

log = logging.getLogger(__name__)

_MAX_CHARS = 1400


def resolve_target_file(query: str, ctx: ActionContext) -> Path | None:
    raw = (query or "").strip().strip('"').strip("'")
    if not raw:
        return None
    direct = Path(expand(raw))
    if direct.is_file():
        return direct
    res = find_files.run(raw, ctx)
    for m in res.files:
        if m.is_file():
            return m
    return None


def run(argument: str, ctx: ActionContext) -> ActionResult:
    path = resolve_target_file(argument, ctx)
    if path is None:
        return ActionResult.failure(f'Could not find file "{argument}" to read.')

    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        log.warning("Could not read %s: %s", path, exc)
        return ActionResult.failure(f"Could not read {path.name}: {exc}")

    snippet = raw[:_MAX_CHARS].strip()
    if len(raw) > _MAX_CHARS:
        snippet += "\n... (truncated)"
    if not snippet:
        return ActionResult.success(f"{path.name} is empty.")
    return ActionResult.success(f"{path.name}:\n{snippet}")
