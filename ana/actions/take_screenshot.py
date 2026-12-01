"""Screen capture action: builds a ScreenshotPlan executed safely on the Qt UI thread."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ana.actions.base import ActionContext, ActionResult
from ana.core.config import expand


@dataclass(frozen=True)
class ScreenshotPlan:
    """Pending screenshot capture to execute on the Qt UI thread."""

    destination: Path


def _sanitize_name(raw: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', "_", (raw or "").strip())
    cleaned = cleaned.strip(". ")
    if not cleaned:
        return ""
    if cleaned.lower().endswith(".png"):
        cleaned = cleaned[:-4]
    return cleaned[:64]


def run(argument: str, _ctx: ActionContext) -> ActionResult:
    screenshots_dir = Path(expand(r"%USERPROFILE%\Pictures\Screenshots"))
    custom = _sanitize_name(argument)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"{custom}.png" if custom else f"ana_{stamp}.png"
    dest = screenshots_dir / filename
    return ActionResult.success(
        f"Saving screenshot to {filename}",
        plan=ScreenshotPlan(destination=dest),
    )
