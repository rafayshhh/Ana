"""File & clipboard utilities: create folder, remove background, convert formats, copy/paste."""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from ana.actions.base import ActionContext, ActionResult
from ana.actions.open_folder import resolve_folder
from ana.actions.read_file import resolve_target_file
from ana.core.config import expand

log = logging.getLogger(__name__)

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
_CONVERT_RE = re.compile(r"(.+?)\s+(?:to|into|as)\s+\.?([a-z0-9]+)$", re.IGNORECASE)
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".ico", ".tiff"}
_MEDIA_EXTS = {".mp3", ".wav", ".ogg", ".flac", ".m4a", ".mp4", ".mkv", ".mov", ".webm", ".avi", ".gif"}


@dataclass(frozen=True)
class CopyPlan:
    text: str


@dataclass(frozen=True)
class PastePlan:
    text: str


def run_create_folder(argument: str, ctx: ActionContext) -> ActionResult:
    raw = (argument or "").strip().strip('"').strip("'")
    if not raw:
        return ActionResult.failure("What should I name the new folder?")

    if " in " in raw.lower():
        name_part, parent_part = raw.rsplit(" in ", 1)
        parent = resolve_folder(parent_part.strip(), ctx)
        if parent is None:
            return ActionResult.failure(f'Could not find parent folder "{parent_part.strip()}".')
        folder_name = re.sub(r'[<>:"/\\|?*]', "_", name_part.strip())
        target = parent / folder_name
    else:
        expanded = Path(expand(raw))
        if expanded.is_absolute():
            target = expanded
        else:
            desktop = Path(expand(r"%USERPROFILE%\Desktop"))
            base = desktop if desktop.is_dir() else ctx.config.root
            target = base / re.sub(r'[<>:"/\\|?*]', "_", raw)

    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return ActionResult.failure(f"Could not create folder: {exc}")
    return ActionResult.success(f"Created folder {target.name} at {target.parent}")


def run_remove_background(argument: str, ctx: ActionContext) -> ActionResult:
    path = resolve_target_file(argument, ctx)
    if path is None:
        return ActionResult.failure(f'Could not find image "{argument}".')

    out_path = path.with_name(f"{path.stem}_nobg.png")
    try:
        from PIL import Image
        from rembg import remove

        with Image.open(path) as img:
            result = remove(img)
            result.save(out_path, "PNG")
        return ActionResult.success(f"Removed background -> {out_path.name}")
    except ImportError:
        return ActionResult.failure("Background removal requires 'rembg' and 'Pillow' in .venv.")
    except Exception as exc:  # noqa: BLE001
        return ActionResult.failure(f"Background removal failed: {exc}")


def _find_ffmpeg() -> str | None:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return None


def run_convert_file(argument: str, ctx: ActionContext) -> ActionResult:
    m = _CONVERT_RE.match((argument or "").strip())
    if not m:
        return ActionResult.failure('Say what to convert, e.g. "convert photo.png to jpg".')

    src_query, target_fmt = m.group(1).strip(), m.group(2).strip().lower()
    src = resolve_target_file(src_query, ctx)
    if src is None:
        return ActionResult.failure(f'Could not find file "{src_query}" to convert.')

    dst = src.with_suffix(f".{target_fmt}")
    if dst == src:
        dst = src.with_name(f"{src.stem}_converted.{target_fmt}")

    src_ext = src.suffix.lower()
    dst_ext = f".{target_fmt}"

    if src_ext in _IMAGE_EXTS and dst_ext in _IMAGE_EXTS:
        try:
            from PIL import Image

            with Image.open(src) as img:
                out_img = img.convert("RGB") if dst_ext in {".jpg", ".jpeg", ".bmp"} else img
                out_img.save(dst)
            return ActionResult.success(f"Converted {src.name} -> {dst.name}")
        except Exception as exc:  # noqa: BLE001
            return ActionResult.failure(f"Image conversion failed: {exc}")

    if src_ext in {".txt", ".md", ".html"} and dst_ext in {".txt", ".md", ".html"}:
        content = src.read_text(encoding="utf-8", errors="replace")
        if dst_ext == ".html":
            content = f"<html><body><pre>{content}</pre></body></html>"
        dst.write_text(content, encoding="utf-8")
        return ActionResult.success(f"Converted {src.name} -> {dst.name}")

    if src_ext in _MEDIA_EXTS or dst_ext in _MEDIA_EXTS:
        ffmpeg = _find_ffmpeg()
        if not ffmpeg:
            return ActionResult.failure("Media conversion requires ffmpeg or imageio-ffmpeg.")
        res = subprocess.run(
            [ffmpeg, "-y", "-i", str(src), str(dst)],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
            creationflags=_NO_WINDOW,
        )
        if res.returncode == 0 and dst.is_file():
            return ActionResult.success(f"Converted {src.name} -> {dst.name}")
        return ActionResult.failure(f"ffmpeg conversion failed for {src.name}.")

    return ActionResult.failure(f"Cannot convert {src_ext} to {dst_ext} yet.")


def run_copy_text(argument: str, _ctx: ActionContext) -> ActionResult:
    text = (argument or "").strip()
    if not text:
        return ActionResult.failure("Copy what?")
    return ActionResult.success("Copied to clipboard.", plan=CopyPlan(text=text))


def run_paste_text(argument: str, _ctx: ActionContext) -> ActionResult:
    return ActionResult.success("Pasting...", plan=PastePlan(text=(argument or "").strip()))
