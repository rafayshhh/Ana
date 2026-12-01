"""Window-perching helper: finds the top-right ledge of the active desktop window."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes


def find_active_window_perch(
    sprite_size: int,
    exclude_hwnd: int = 0,
) -> tuple[int, int] | None:
    """Return (x, y) to perch Ana on the top-right edge of the foreground window, or None."""
    if os.name != "nt":
        return None
    try:
        user32 = ctypes.windll.user32
        hwnd = int(user32.GetForegroundWindow() or 0)
        if not hwnd or hwnd == exclude_hwnd:
            return None
        if user32.IsIconic(hwnd):
            return None
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
        width = rect.right - rect.left
        height = rect.bottom - rect.top
        if width < sprite_size + 80 or height < 120:
            return None
        x = rect.right - sprite_size - 16
        y = max(0, rect.top - int(sprite_size * 0.72))
        return x, y
    except Exception:  # noqa: BLE001
        return None


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", ctypes.c_ulong),
    ]


def is_fullscreen_app_active(exclude_hwnd: int = 0) -> bool:
    """Return True if a non-shell foreground window covers its entire monitor."""
    if os.name != "nt":
        return False
    try:
        user32 = ctypes.windll.user32
        hwnd = int(user32.GetForegroundWindow() or 0)
        if not hwnd or hwnd == exclude_hwnd or user32.IsIconic(hwnd):
            return False
        cls_buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls_buf, 64)
        if cls_buf.value in {"Progman", "WorkerW", "Shell_TrayWnd"}:
            return False
        wrect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(wrect)):
            return False
        monitor = user32.MonitorFromWindow(hwnd, 2)
        if not monitor:
            return False
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not user32.GetMonitorInfoW(monitor, ctypes.byref(mi)):
            return False
        m = mi.rcMonitor
        return (
            wrect.left <= m.left + 2
            and wrect.top <= m.top + 2
            and wrect.right >= m.right - 2
            and wrect.bottom >= m.bottom - 2
        )
    except Exception:  # noqa: BLE001
        return False
