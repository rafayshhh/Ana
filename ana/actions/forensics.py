"""Read-only defensive digital forensics toolkit with HTML/JSON reporting & integrity hashes."""

from __future__ import annotations

import hashlib
import html
import json
import logging
import math
import os
import re
import struct
import subprocess
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import requests

from ana.actions.base import ActionContext, ActionResult
from ana.actions.read_file import resolve_target_file
from ana.core.config import Config, expand
from ana.core.keys import GeminiKeyPool
from ana.core.usage import UsageTracker, format_key_label

log = logging.getLogger(__name__)
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0

_MAGIC_SIGNATURES: tuple[tuple[bytes, str, set[str]], ...] = (
    (b"\x89PNG\r\n\x1a\n", "PNG image", {".png"}),
    (b"\xff\xd8\xff", "JPEG image", {".jpg", ".jpeg"}),
    (b"%PDF-", "PDF document", {".pdf"}),
    (b"PK\x03\x04", "ZIP / Office / JAR archive", {".zip", ".docx", ".xlsx", ".pptx", ".jar", ".apk"}),
    (b"MZ", "Windows PE executable", {".exe", ".dll", ".sys"}),
    (b"\x7fELF", "ELF binary", {".elf", ".so", ""}),
    (b"ID3", "MP3 audio", {".mp3"}),
    (b"RIFF", "RIFF (WAV/AVI/WEBP)", {".wav", ".avi", ".webp"}),
)

_SUSPICIOUS_APIS: frozenset[str] = frozenset({
    "VirtualAllocEx",
    "WriteProcessMemory",
    "CreateRemoteThread",
    "NtUnmapViewOfSection",
    "SetWindowsHookEx",
    "URLDownloadToFile",
    "ShellExecute",
    "WinExec",
    "IsDebuggerPresent",
    "CryptEncrypt",
})


@dataclass(frozen=True)
class HashLookupPlan:
    """Deferred VirusTotal hash-only reputation lookup (never uploads files, asks first)."""

    sha256: str
    label: str


def shannon_entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = Counter(data)
    total = len(data)
    return -sum((c / total) * math.log2(c / total) for c in counts.values())


def detect_magic(head: bytes, suffix: str) -> tuple[str, bool]:
    for sig, label, exts in _MAGIC_SIGNATURES:
        if head.startswith(sig):
            mismatch = bool(suffix) and suffix.lower() not in exts
            return label, mismatch
    return "Unknown / Plaintext", False


def _run_ps(script: str, timeout: float = 8.0) -> str:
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


def save_forensic_report(
    report: dict,
    kind: str,
    root: Path,
) -> tuple[Path, Path, str]:
    """Save a read-only forensic report as JSON + HTML with SHA-256 integrity hash."""
    out_dir = root / "logs" / "forensics"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_kind = re.sub(r"[^a-zA-Z0-9_-]", "_", kind)

    payload = {
        "mode": "READ-ONLY",
        "kind": kind,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "data": report,
    }
    json_bytes = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
    digest = hashlib.sha256(json_bytes).hexdigest()
    payload["integrity_sha256"] = digest

    json_path = out_dir / f"{stamp}_{safe_kind}.json"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    html_path = out_dir / f"{stamp}_{safe_kind}.html"
    pretty_json = html.escape(json.dumps(payload["data"], indent=2, ensure_ascii=False))
    html_doc = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>Ana Forensics [{html.escape(kind)}]</title>"
        "<style>body{background:#0f0b1a;color:#f4ecff;font-family:Consolas,monospace;padding:20px;}"
        ".badge{display:inline-block;border:1px solid #5ef2ff;color:#5ef2ff;padding:2px 8px;border-radius:4px;font-size:12px;}"
        "pre{background:#1a1330;border:1px solid #3c2c66;padding:14px;border-radius:8px;overflow:auto;}</style>"
        f"</head><body><h2>ANA DIGITAL FORENSICS // {html.escape(kind.upper())} "
        "<span class='badge'>READ-ONLY</span></h2>"
        f"<p>Generated: {html.escape(payload['generated_at'])}<br>"
        f"Report SHA-256: <code>{digest}</code></p>"
        f"<pre>{pretty_json}</pre></body></html>"
    )
    html_path.write_text(html_doc, encoding="utf-8")
    return json_path, html_path, digest


def explain_report_with_llm(report: dict, kind: str, config: Config) -> str:
    """Optionally explain a forensic report in plain English, tracking tokens under 'forensics'."""
    if not config.llm.enabled:
        return ""
    pool = GeminiKeyPool(config.root)
    candidates = pool.candidates(config.llm.model)
    if not candidates:
        return ""
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        return ""

    tracker = UsageTracker(config.root / "logs" / "ana.db")
    snippet = json.dumps(report, ensure_ascii=False)[:4000]
    prompt = (
        "Explain the following read-only defensive Windows forensic findings in 3-5 clear, "
        "plain-English sentences. Highlight anything suspicious or reassuring:\n"
        f"{snippet}"
    )
    for key_num, api_key in candidates:
        t0 = time.monotonic()
        try:
            client = genai.Client(api_key=api_key)
            resp = client.models.generate_content(
                model=config.llm.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.2,
                    max_output_tokens=300,
                    http_options=types.HttpOptions(timeout=12_000),
                ),
            )
            pool.mark_success(key_num, config.llm.model)
            tracker.record_gemini(
                feature="forensics",
                action=f"explain_{kind}",
                model=config.llm.model,
                key_label=format_key_label(key_num, api_key),
                status="ok",
                latency_ms=int((time.monotonic() - t0) * 1000),
                response=resp,
            )
            return (resp.text or "").strip()
        except Exception as exc:  # noqa: BLE001
            reason = pool.mark_failure(key_num, exc, config.llm.model)
            tracker.record_gemini(
                feature="forensics",
                action=f"explain_{kind}",
                model=config.llm.model,
                key_label=format_key_label(key_num, api_key),
                status=reason,
                latency_ms=int((time.monotonic() - t0) * 1000),
            )
    return ""


# ── Forensic Modules (Read-Only) ────────────────────────────────────────────


def persistence_check() -> dict:
    """Inspect Run/RunOnce registry keys, Startup folders, scheduled tasks, and auto-start services."""
    startup_items: list[str] = []
    for folder in (
        Path(expand(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup")),
        Path(expand(r"%ProgramData%\Microsoft\Windows\Start Menu\Programs\Startup")),
    ):
        if folder.is_dir():
            for child in folder.iterdir():
                if child.name.lower() != "desktop.ini":
                    startup_items.append(str(child))

    reg_raw = _run_ps(
        "@("
        "Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run' -ErrorAction SilentlyContinue; "
        "Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\RunOnce' -ErrorAction SilentlyContinue; "
        "Get-ItemProperty 'HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run' -ErrorAction SilentlyContinue; "
        "Get-ItemProperty 'HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\RunOnce' -ErrorAction SilentlyContinue"
        ") | ForEach-Object { $_.PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' } | ForEach-Object { \"$($_.Name)=$($_.Value)\" } }"
    )
    tasks_raw = _run_ps(
        "Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.State -ne 'Disabled' } | "
        "Select-Object -First 20 TaskName, TaskPath | ForEach-Object { \"$($_.TaskPath)$($_.TaskName)\" }"
    )
    services_raw = _run_ps(
        "Get-CimInstance Win32_Service -Filter \"StartMode='Auto'\" -ErrorAction SilentlyContinue | "
        "Select-Object -First 25 Name, PathName | ForEach-Object { \"$($_.Name): $($_.PathName)\" }"
    )
    return {
        "registry_run": [line for line in reg_raw.splitlines() if line.strip()],
        "startup_folders": startup_items,
        "scheduled_tasks": [line for line in tasks_raw.splitlines() if line.strip()],
        "autostart_services": [line for line in services_raw.splitlines() if line.strip()],
    }


def process_audit() -> dict:
    """Audit running processes: path, parent, odd-location flags, signature check, and net connections."""
    findings: list[dict] = []
    odd_markers = ("\\temp\\", "\\appdata\\local\\temp", "\\users\\public\\")
    try:
        import psutil

        conn_by_pid: dict[int, list[str]] = defaultdict(list)
        try:
            for c in psutil.net_connections(kind="inet"):
                if c.pid and c.status == "ESTABLISHED" and c.raddr:
                    conn_by_pid[c.pid].append(f"{c.raddr.ip}:{c.raddr.port}")
        except Exception as exc:  # noqa: BLE001
            log.debug("Process net connections skipped: %s", exc)

        for proc in psutil.process_iter(["pid", "ppid", "name", "exe"]):
            info = proc.info
            exe = str(info.get("exe") or "")
            pid = int(info.get("pid") or 0)
            odd = any(m in exe.lower() for m in odd_markers) if exe else False
            conns = conn_by_pid.get(pid, [])
            if odd or conns:
                findings.append({
                    "pid": pid,
                    "ppid": info.get("ppid"),
                    "name": info.get("name"),
                    "exe": exe,
                    "odd_location": odd,
                    "connections": conns[:5],
                })
    except ImportError:
        pass
    return {"flagged_or_connected_processes": findings[:40]}


def analyze_pe(path: Path) -> dict:
    """Pure-Python read-only PE header, section entropy, and suspicious import scanner."""
    data = path.read_bytes()[: 16 * 1024 * 1024]
    if len(data) < 64 or not data.startswith(b"MZ"):
        return {"error": "Not a valid PE (MZ) file."}
    pe_offset = struct.unpack_from("<I", data, 0x3C)[0]
    if pe_offset + 24 > len(data) or data[pe_offset : pe_offset + 4] != b"PE\x00\x00":
        return {"error": "Invalid PE signature."}

    machine, num_sections, timestamp_raw, _, _, opt_size, _ = struct.unpack_from(
        "<HHIIIHH", data, pe_offset + 4
    )
    if timestamp_raw:
        try:
            compile_time = datetime.fromtimestamp(timestamp_raw).strftime("%Y-%m-%d %H:%M:%S")
        except (OSError, OverflowError, ValueError):
            compile_time = f"0x{timestamp_raw:08x} (invalid)"
    else:
        compile_time = "0"
    sec_table_off = pe_offset + 24 + opt_size
    sections: list[dict] = []
    for i in range(min(num_sections, 32)):
        off = sec_table_off + i * 40
        if off + 40 > len(data):
            break
        sec_name = data[off : off + 8].split(b"\x00", 1)[0].decode("ascii", errors="ignore")
        raw_size, raw_ptr = struct.unpack_from("<II", data, off + 16)
        sec_bytes = data[raw_ptr : raw_ptr + min(raw_size, 512_000)] if raw_ptr < len(data) else b""
        sections.append({
            "name": sec_name,
            "size": raw_size,
            "entropy": round(shannon_entropy(sec_bytes), 3),
        })

    ascii_strings = {s.decode("ascii", errors="ignore") for s in re.findall(rb"[A-Za-z0-9_.]{4,40}", data[:512_000])}
    dlls = sorted(s for s in ascii_strings if s.lower().endswith(".dll"))[:20]
    suspicious_apis = sorted(api for api in _SUSPICIOUS_APIS if api in ascii_strings)
    sig_status = _run_ps(f"(Get-AuthenticodeSignature '{path!s}').Status") or "Unknown"

    return {
        "file": str(path),
        "machine": hex(machine),
        "compile_time": compile_time,
        "signature_status": sig_status,
        "sections": sections,
        "imported_dll_hints": dlls,
        "suspicious_api_hints": suspicious_apis,
    }


def collect_timeline(root_dirs: list[Path], hours: int = 24) -> dict:
    """Collect recent files (modified in last `hours`), USB history, DNS cache, and hosts file."""
    cutoff = time.time() - max(1, hours) * 3600
    recent_files: list[dict] = []
    for base in root_dirs[:4]:
        if not base.is_dir():
            continue
        try:
            for item in base.iterdir():
                if item.is_file():
                    st = item.stat()
                    if st.st_mtime >= cutoff:
                        recent_files.append({
                            "path": str(item),
                            "modified": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                            "size": st.st_size,
                        })
        except OSError:
            continue
    recent_files.sort(key=lambda x: x["modified"], reverse=True)

    usb_raw = _run_ps("Get-ChildItem 'HKLM:\\SYSTEM\\CurrentControlSet\\Enum\\USBSTOR' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty PSChildName")
    dns_raw = _run_ps("Get-DnsClientCache -ErrorAction SilentlyContinue | Select-Object -First 25 Entry, Data | ForEach-Object { \"$($_.Entry) -> $($_.Data)\" }")
    hosts_path = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "drivers" / "etc" / "hosts"
    hosts_lines: list[str] = []
    if hosts_path.is_file():
        try:
            hosts_lines = [
                ln.strip()
                for ln in hosts_path.read_text(encoding="utf-8", errors="ignore").splitlines()
                if ln.strip() and not ln.strip().startswith("#")
            ]
        except OSError:
            pass

    return {
        "window_hours": hours,
        "recent_files": recent_files[:30],
        "usb_history": [ln for ln in usb_raw.splitlines() if ln.strip()],
        "dns_cache": [ln for ln in dns_raw.splitlines() if ln.strip()],
        "hosts_custom_entries": hosts_lines,
    }


def event_log_summary() -> dict:
    """Summarize Security 4625 failed logins, System 7045 new services, and PowerShell 4104."""
    failed_4625 = _run_ps(
        "Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4625} -MaxEvents 10 -ErrorAction SilentlyContinue | "
        "ForEach-Object { \"$($_.TimeCreated): $($_.Message -replace '\\s+',' ' | Select-Object -First 1)\" }"
    )
    svc_7045 = _run_ps(
        "Get-WinEvent -FilterHashtable @{LogName='System'; Id=7045} -MaxEvents 10 -ErrorAction SilentlyContinue | "
        "ForEach-Object { \"$($_.TimeCreated): $($_.Message -replace '\\s+',' ')\" }"
    )
    ps_4104 = _run_ps(
        "Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-PowerShell/Operational'; Id=4104} -MaxEvents 10 -ErrorAction SilentlyContinue | "
        "ForEach-Object { \"$($_.TimeCreated): $($_.Message.Substring(0, [Math]::Min(120, $_.Message.Length)))\" }"
    )
    note = "" if failed_4625 else "Security log (4625) may require Administrator privileges."
    return {
        "failed_logins_4625": [ln[:160] for ln in failed_4625.splitlines() if ln.strip()],
        "new_services_7045": [ln[:160] for ln in svc_7045.splitlines() if ln.strip()],
        "powershell_4104": [ln[:160] for ln in ps_4104.splitlines() if ln.strip()],
        "note": note,
    }


def folder_sweep(folder: Path) -> dict:
    """Read-only sweep of a folder: hidden files, duplicate SHA-256 hashes, extension spoofing, and ADS."""
    if not folder.is_dir():
        return {"error": f"Folder not found: {folder}"}
    hidden: list[str] = []
    by_hash: dict[str, list[str]] = defaultdict(list)
    spoofed: list[dict] = []

    for item in list(folder.iterdir())[:200]:
        if not item.is_file():
            continue
        if item.name.startswith("."):
            hidden.append(item.name)
        elif sys.platform == "win32":
            try:
                import stat

                attrs = item.stat().st_file_attributes  # type: ignore[attr-defined]
                if attrs & stat.FILE_ATTRIBUTE_HIDDEN:
                    hidden.append(item.name)
            except Exception as exc:  # noqa: BLE001
                log.debug("Hidden attribute check skipped: %s", exc)
        try:
            data = item.read_bytes()[: 8 * 1024 * 1024]
            by_hash[hashlib.sha256(data).hexdigest()].append(item.name)
            label, mismatch = detect_magic(data[:16], item.suffix)
            if mismatch:
                spoofed.append({"file": item.name, "actual_magic": label})
        except OSError:
            continue

    duplicates = [names for names in by_hash.values() if len(names) > 1]
    ads_raw = _run_ps(
        f"Get-ChildItem -LiteralPath '{folder!s}' -File -ErrorAction SilentlyContinue | "
        "ForEach-Object { Get-Item -LiteralPath $_.FullName -Stream * -ErrorAction SilentlyContinue } | "
        "Where-Object { $_.Stream -ne ':$DATA' } | ForEach-Object { \"$($_.FileName):$($_.Stream)\" }"
    )
    return {
        "folder": str(folder),
        "hidden_files": hidden,
        "duplicates": duplicates,
        "extension_spoofing": spoofed,
        "alternate_data_streams": [ln for ln in ads_raw.splitlines() if ln.strip()],
    }


def execute_hash_lookup(plan: HashLookupPlan) -> ActionResult:
    """Query VirusTotal API v3 using ONLY the SHA-256 hash (never uploads files)."""
    vt_key = os.environ.get("VIRUSTOTAL_API_KEY", "").strip()
    if not vt_key:
        return ActionResult.failure("VIRUSTOTAL_API_KEY is not set in .env.")
    try:
        resp = requests.get(
            f"https://www.virustotal.com/api/v3/files/{plan.sha256}",
            headers={"x-apikey": vt_key},
            timeout=10,
        )
        if resp.status_code == 404:
            return ActionResult.success(f"VirusTotal: hash {plan.sha256[:16]}... has no record.")
        if resp.status_code != 200:
            return ActionResult.failure(f"VirusTotal returned HTTP {resp.status_code}.")
        stats = resp.json().get("data", {}).get("attributes", {}).get("last_analysis_stats", {})
        return ActionResult.success(
            f"VirusTotal ({plan.label}): malicious={stats.get('malicious', 0)}, "
            f"suspicious={stats.get('suspicious', 0)}, harmless={stats.get('harmless', 0)}."
        )
    except requests.RequestException as exc:
        return ActionResult.failure(f"VirusTotal lookup failed: {exc}")


def _network_forensics() -> ActionResult:
    try:
        import psutil

        conns = psutil.net_connections(kind="inet")
        established = [c for c in conns if c.status == "ESTABLISHED"]
        listening = [c for c in conns if c.status == "LISTEN"]
        lines = [f"[READ-ONLY] Network Forensics: {len(established)} established, {len(listening)} listening sockets"]
        for c in established[:8]:
            raddr = f"{c.raddr.ip}:{c.raddr.port}" if c.raddr else "-"
            lines.append(f"  ESTAB pid={c.pid} local={c.laddr.ip}:{c.laddr.port} -> {raddr}")
        return ActionResult.success("\n".join(lines))
    except Exception as exc:  # noqa: BLE001
        return ActionResult.failure(f"Network forensics failed: {exc}")


def run(argument: str, ctx: ActionContext) -> ActionResult:
    arg = (argument or "").strip()
    low = arg.lower()
    want_explain = "explain" in low

    if not arg or any(w in low for w in ("network", "ports", "connections", "sockets")):
        return _network_forensics()

    if any(w in low for w in ("persistence", "startup", "autorun", "scheduled task")):
        data = persistence_check()
        j_path, h_path, digest = save_forensic_report(data, "persistence", ctx.config.root)
        summary = (
            f"[READ-ONLY] Persistence check: {len(data['registry_run'])} Run keys, "
            f"{len(data['startup_folders'])} Startup items, {len(data['scheduled_tasks'])} tasks. "
            f"Saved {h_path.name} (SHA-256 {digest[:12]}...)."
        )
        if want_explain:
            exp = explain_report_with_llm(data, "persistence", ctx.config)
            if exp:
                summary += f"\n\nExplanation: {exp}"
        return ActionResult.success(summary, files=[h_path, j_path])

    if any(w in low for w in ("process", "processes", "process audit")):
        data = process_audit()
        j_path, h_path, digest = save_forensic_report(data, "processes", ctx.config.root)
        cnt = len(data["flagged_or_connected_processes"])
        summary = f"[READ-ONLY] Process audit: {cnt} connected/odd-location processes. Saved {h_path.name} (SHA-256 {digest[:12]}...)."
        if want_explain:
            exp = explain_report_with_llm(data, "processes", ctx.config)
            if exp:
                summary += f"\n\nExplanation: {exp}"
        return ActionResult.success(summary, files=[h_path, j_path])

    if any(w in low for w in ("timeline", "usb", "dns", "hosts")):
        data = collect_timeline(ctx.config.resolved_search_dirs(), hours=24)
        j_path, h_path, digest = save_forensic_report(data, "timeline", ctx.config.root)
        summary = (
            f"[READ-ONLY] Timeline: {len(data['recent_files'])} recent files, "
            f"{len(data['usb_history'])} USB entries, {len(data['dns_cache'])} DNS entries. "
            f"Saved {h_path.name} (SHA-256 {digest[:12]}...)."
        )
        return ActionResult.success(summary, files=[h_path, j_path])

    if any(w in low for w in ("event", "events", "4625", "7045", "4104")):
        data = event_log_summary()
        j_path, h_path, digest = save_forensic_report(data, "events", ctx.config.root)
        summary = (
            f"[READ-ONLY] Event Log: {len(data['failed_logins_4625'])} failed logins, "
            f"{len(data['new_services_7045'])} new services, {len(data['powershell_4104'])} PS blocks. "
            f"Saved {h_path.name} (SHA-256 {digest[:12]}...)."
        )
        if data.get("note"):
            summary += f" Note: {data['note']}"
        return ActionResult.success(summary, files=[h_path, j_path])

    if any(w in low for w in ("sweep", "duplicates", "spoof", "ads", "hidden")):
        target_dir = ctx.config.resolved_search_dirs()[0] if ctx.config.resolved_search_dirs() else ctx.config.root
        for d in ctx.config.resolved_search_dirs():
            if d.name.lower() in low:
                target_dir = d
                break
        data = folder_sweep(target_dir)
        j_path, h_path, digest = save_forensic_report(data, "sweep", ctx.config.root)
        summary = (
            f"[READ-ONLY] Folder sweep ({target_dir.name}): {len(data.get('hidden_files', []))} hidden, "
            f"{len(data.get('duplicates', []))} duplicate groups, {len(data.get('extension_spoofing', []))} spoofed, "
            f"{len(data.get('alternate_data_streams', []))} ADS. Saved {h_path.name} (SHA-256 {digest[:12]}...)."
        )
        return ActionResult.success(summary, files=[h_path, j_path])

    if "virustotal" in low or "reputation" in low:
        m_hash = re.search(r"\b([a-fA-F0-9]{64})\b", arg)
        if m_hash:
            sha = m_hash.group(1).lower()
            return ActionResult.success(
                f"Confirm VirusTotal hash-only lookup for {sha[:16]}...?",
                plan=HashLookupPlan(sha256=sha, label=sha[:16]),
            )

    clean_target = arg.replace("explain", "").strip()
    path: Path | None = resolve_target_file(clean_target, ctx)
    if path is None:
        return ActionResult.failure(f'Could not find "{arg}" for forensic inspection.')

    data = path.read_bytes()[: 16 * 1024 * 1024]  # bound read to 16 MB
    stat = path.stat()
    md5 = hashlib.md5(data, usedforsecurity=False).hexdigest()
    sha256 = hashlib.sha256(data).hexdigest()
    ent = shannon_entropy(data[:262144])
    magic_label, mismatch = detect_magic(data[:16], path.suffix)

    if "virustotal" in low or "reputation" in low:
        return ActionResult.success(
            f"Confirm VirusTotal hash-only lookup for {path.name} ({sha256[:16]}...)?",
            plan=HashLookupPlan(sha256=sha256, label=path.name),
        )

    strings = re.findall(rb"[ -~]{6,}", data[:131072])
    sample_strings = [s.decode("ascii", errors="ignore") for s in strings[:5]]

    report_data: dict = {
        "file": path.name,
        "size": stat.st_size,
        "magic": magic_label,
        "extension_mismatch": mismatch,
        "entropy": round(ent, 3),
        "md5": md5,
        "sha256": sha256,
    }
    if path.suffix.lower() in {".exe", ".dll", ".sys"} or "pe" in low:
        report_data["pe"] = analyze_pe(path)

    j_path, h_path, digest = save_forensic_report(report_data, f"file_{path.stem}", ctx.config.root)
    lines = [
        f"[READ-ONLY] Forensic Report: {path.name} ({stat.st_size:,} bytes)",
        f"Magic Signature: {magic_label}" + (" [EXTENSION MISMATCH!]" if mismatch else ""),
        f"Entropy (0-8): {ent:.3f}" + (" (packed/encrypted)" if ent > 7.2 else ""),
        f"MD5:    {md5}",
        f"SHA256: {sha256}",
        f"MACB: M={datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S')} | C={datetime.fromtimestamp(stat.st_ctime).strftime('%Y-%m-%d %H:%M:%S')}",
        f"Saved Report: {h_path.name} (Integrity SHA-256: {digest[:12]}...)",
    ]
    if "pe" in report_data and "error" not in report_data["pe"]:
        pe = report_data["pe"]
        lines.append(f"PE: compile={pe['compile_time']} sig={pe['signature_status']} suspicious_apis={pe['suspicious_api_hints']}")
    if sample_strings:
        lines.append("Sample ASCII strings: " + " | ".join(s[:40] for s in sample_strings))
    if want_explain:
        exp = explain_report_with_llm(report_data, "file", ctx.config)
        if exp:
            lines.append(f"Explanation: {exp}")
    return ActionResult.success("\n".join(lines), files=[h_path, j_path])
