"""Digital forensics toolkit: hashes, entropy, magic-byte signatures, strings, and network trace."""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

from ana.actions.base import ActionContext, ActionResult
from ana.actions.read_file import resolve_target_file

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


def _network_forensics() -> ActionResult:
    try:
        import psutil

        conns = psutil.net_connections(kind="inet")
        established = [c for c in conns if c.status == "ESTABLISHED"]
        listening = [c for c in conns if c.status == "LISTEN"]
        lines = [f"Network Forensics: {len(established)} established, {len(listening)} listening sockets"]
        for c in established[:8]:
            raddr = f"{c.raddr.ip}:{c.raddr.port}" if c.raddr else "-"
            lines.append(f"  ESTAB pid={c.pid} local={c.laddr.ip}:{c.laddr.port} -> {raddr}")
        return ActionResult.success("\n".join(lines))
    except Exception as exc:  # noqa: BLE001
        return ActionResult.failure(f"Network forensics failed: {exc}")


def run(argument: str, ctx: ActionContext) -> ActionResult:
    arg = (argument or "").strip()
    if not arg or any(w in arg.lower() for w in ("network", "ports", "connections", "sockets")):
        return _network_forensics()

    path: Path | None = resolve_target_file(arg, ctx)
    if path is None:
        return ActionResult.failure(f'Could not find "{arg}" for forensic inspection.')

    data = path.read_bytes()[: 16 * 1024 * 1024]  # bound read to 16 MB
    stat = path.stat()
    md5 = hashlib.md5(data, usedforsecurity=False).hexdigest()
    sha256 = hashlib.sha256(data).hexdigest()
    ent = shannon_entropy(data[:262144])
    magic_label, mismatch = detect_magic(data[:16], path.suffix)

    strings = re.findall(rb"[ -~]{6,}", data[:131072])
    sample_strings = [s.decode("ascii", errors="ignore") for s in strings[:5]]

    lines = [
        f"Forensic Report: {path.name} ({stat.st_size:,} bytes)",
        f"Magic Signature: {magic_label}" + (" [EXTENSION MISMATCH!]" if mismatch else ""),
        f"Entropy (0-8): {ent:.3f}" + (" (packed/encrypted)" if ent > 7.2 else ""),
        f"MD5:    {md5}",
        f"SHA256: {sha256}",
        f"MACB: M={datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S')} | C={datetime.fromtimestamp(stat.st_ctime).strftime('%Y-%m-%d %H:%M:%S')}",
    ]
    if sample_strings:
        lines.append("Sample ASCII strings: " + " | ".join(s[:40] for s in sample_strings))
    return ActionResult.success("\n".join(lines))
