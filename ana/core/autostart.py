"""Start Ana when the current user signs in to Windows.

Uses the current-user Run key, so no administrator rights are required.
"""

from __future__ import annotations

import sys
import winreg
from pathlib import Path

from ana.core.config import PROJECT_ROOT

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "Ana"
LEGACY_VALUE_NAME = "FEX"


def launch_command() -> str:
    """Quoted command Windows should run at sign-in."""
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        return f'"{exe}" --autostart'
    pythonw = (PROJECT_ROOT / ".venv" / "Scripts" / "pythonw.exe").resolve()
    main_py = (PROJECT_ROOT / "main.py").resolve()
    return f'"{pythonw}" "{main_py}" --autostart'


def is_enabled() -> bool:
    """True when the Ana Run value is present."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, VALUE_NAME)
    except FileNotFoundError:
        return False
    except OSError:
        return False
    return True


def enable() -> None:
    """Write the Ana Run value and clean up any legacy FEX entry."""
    if not getattr(sys, "frozen", False):
        pythonw = PROJECT_ROOT / ".venv" / "Scripts" / "pythonw.exe"
        if not pythonw.is_file():
            raise FileNotFoundError(pythonw)
    command = launch_command()
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command)
        try:
            winreg.DeleteValue(key, LEGACY_VALUE_NAME)
        except FileNotFoundError:
            pass


def disable() -> None:
    """Remove the Ana Run value (and any legacy FEX entry)."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            for name in (VALUE_NAME, LEGACY_VALUE_NAME):
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    continue
    except FileNotFoundError:
        return
