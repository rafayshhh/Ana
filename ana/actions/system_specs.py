"""Deep PC hardware specs, SMART storage health, and temperature diagnostics."""

from __future__ import annotations

import logging
import platform
import shutil
import subprocess
import sys

from ana.actions.base import ActionContext, ActionResult

log = logging.getLogger(__name__)
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


def _run_ps(script: str, timeout: float = 5.0) -> str:
    if sys.platform != "win32":
        return ""
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            creationflags=_NO_WINDOW,
        )
        return (res.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _gpu_info() -> str:
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,temperature.gpu,memory.used,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
            creationflags=_NO_WINDOW,
        )
        if res.returncode == 0 and res.stdout.strip():
            parts = [p.strip() for p in res.stdout.strip().splitlines()[0].split(",")]
            if len(parts) >= 4:
                return f"{parts[0]} ({parts[1]}°C, VRAM {parts[2]}/{parts[3]})"
    except (OSError, subprocess.SubprocessError):
        pass
    out = _run_ps("(Get-CimInstance Win32_VideoController | Select-Object -First 1 -ExpandProperty Name)")
    return out or "Integrated/Unknown GPU"


def _storage_health_and_temps() -> list[str]:
    script = (
        "Get-PhysicalDisk | ForEach-Object { "
        "$rel = $_ | Get-StorageReliabilityCounter -ErrorAction SilentlyContinue; "
        "$t = if ($rel -and $rel.Temperature) { \"$($rel.Temperature)C\" } else { 'N/A' }; "
        "$w = if ($rel -and $rel.Wear) { \"wear $($rel.Wear)%\" } else { '' }; "
        "\"$($_.FriendlyName) [$($_.MediaType), $($_.HealthStatus), temp=$t $w]\" "
        "}"
    )
    out = _run_ps(script, timeout=6.0)
    return [line.strip() for line in out.splitlines() if line.strip()]


def _cpu_temp() -> str:
    try:
        import psutil

        if hasattr(psutil, "sensors_temperatures"):
            temps = psutil.sensors_temperatures() or {}
            for entries in temps.values():
                if entries:
                    return f"{entries[0].current:.1f}°C"
    except Exception as exc:  # noqa: BLE001
        log.debug("psutil temperature read skipped: %s", exc)
    out = _run_ps(
        "$t = Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature "
        "-ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty CurrentTemperature; "
        "if ($t) { [math]::Round(($t / 10) - 273.15, 1) }"
    )
    return f"{out}°C" if out else "N/A (requires admin/sensor)"


def run(argument: str, ctx: ActionContext) -> ActionResult:
    lines: list[str] = [f"OS: {platform.system()} {platform.release()} ({platform.machine()})"]
    cpu_name = _run_ps("(Get-CimInstance Win32_Processor | Select-Object -First 1 -ExpandProperty Name)") or platform.processor()
    try:
        import psutil

        freq = psutil.cpu_freq()
        freq_str = f" @ {freq.current / 1000:.2f} GHz" if freq else ""
        mem = psutil.virtual_memory()
        lines.append(f"CPU: {cpu_name} ({psutil.cpu_count(logical=True)} threads{freq_str}, load {psutil.cpu_percent(interval=0.1)}%, temp {_cpu_temp()})")
        lines.append(f"RAM: {mem.used / (1024**3):.1f}/{mem.total / (1024**3):.1f} GB ({mem.percent}%)")
    except ImportError:
        lines.append(f"CPU: {cpu_name} (temp {_cpu_temp()})")

    lines.append(f"GPU: {_gpu_info()}")
    usage = shutil.disk_usage(ctx.config.root)
    lines.append(f"Primary Disk: {usage.free / (1024**3):.0f} GB free / {usage.total / (1024**3):.0f} GB total")

    disks = _storage_health_and_temps()
    if disks:
        lines.append("Storage Health: " + " | ".join(disks))

    return ActionResult.success("\n".join(lines))
