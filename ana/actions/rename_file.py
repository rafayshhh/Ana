"""Rename a file safely upon explicit user request."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from ana.actions.base import ActionContext, ActionResult
from ana.actions.read_file import resolve_target_file

log = logging.getLogger(__name__)

_SPLIT_RE = re.compile(r"\s+(?:to|into|as)\s+|->", re.IGNORECASE)


def run(argument: str, ctx: ActionContext) -> ActionResult:
    parts = [p.strip().strip('"').strip("'") for p in _SPLIT_RE.split((argument or "").strip(), maxsplit=1)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return ActionResult.failure('Say what to rename and the new name, like "rename notes.txt to todo.txt".')

    src = resolve_target_file(parts[0], ctx)
    if src is None:
        return ActionResult.failure(f'Could not find "{parts[0]}" to rename.')

    new_name = Path(parts[1]).name
    # Sanitize Windows-illegal characters: < > : " | ? *
    new_name = re.sub(r'[<>:"|?*]', "_", new_name)
    if not Path(new_name).suffix and src.suffix:
        new_name = f"{new_name}{src.suffix}"
    dst = src.with_name(new_name)

    if dst.exists():
        return ActionResult.failure(f'Cannot rename: "{dst.name}" already exists in {src.parent}.')

    try:
        src.rename(dst)
    except OSError as exc:
        log.warning("Rename failed %s -> %s: %s", src, dst, exc)
        return ActionResult.failure(f"Could not rename {src.name}: {exc}")

    log.info("Renamed %s -> %s", src, dst)
    return ActionResult.success(
        f"Renamed {src.name} to {dst.name}.",
        plan={"undo_kind": "rename_file", "src": str(src), "dst": str(dst)},
    )
