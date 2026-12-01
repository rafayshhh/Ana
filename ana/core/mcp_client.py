"""Lightweight stdio JSON-RPC 2.0 MCP client with cross-plugin taint guarding."""

from __future__ import annotations

import json
import logging
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

MUTATING_ACTIONS: frozenset[str] = frozenset({
    "delete_file",
    "rename_file",
    "organize_files",
    "open_app",
    "open_terminal",
})


class TaintGuard:
    """Tracks whether untrusted external MCP data entered the current turn."""

    def __init__(self) -> None:
        self._tainted = False

    @property
    def tainted(self) -> bool:
        return self._tainted

    def mark_tainted(self) -> None:
        self._tainted = True

    def reset(self) -> None:
        self._tainted = False

    def requires_confirmation(self, action: str) -> bool:
        return self._tainted and action in MUTATING_ACTIONS


@dataclass(frozen=True)
class McpServerSpec:
    name: str
    command: str
    args: tuple[str, ...] = ()


class McpManager:
    """Manages configured stdio MCP servers from mcp_servers.json."""

    def __init__(self, config_path: Path) -> None:
        self._config_path = config_path
        self._lock = threading.Lock()
        self._procs: dict[str, subprocess.Popen] = {}
        self._req_id = 0
        self.specs: dict[str, McpServerSpec] = self._load_specs()

    def _load_specs(self) -> dict[str, McpServerSpec]:
        if not self._config_path.is_file():
            return {}
        try:
            data = json.loads(self._config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            log.warning("Could not parse %s", self._config_path)
            return {}
        servers = data.get("mcpServers") if isinstance(data, dict) else None
        if not isinstance(servers, dict):
            return {}
        out: dict[str, McpServerSpec] = {}
        for name, cfg in servers.items():
            if not isinstance(cfg, dict) or not cfg.get("command"):
                continue
            args = tuple(str(a) for a in (cfg.get("args") or []))
            out[str(name)] = McpServerSpec(name=str(name), command=str(cfg["command"]), args=args)
        return out

    def _ensure_server(self, name: str) -> subprocess.Popen | None:
        spec = self.specs.get(name)
        if spec is None:
            return None
        proc = self._procs.get(name)
        if proc is not None and proc.poll() is None:
            return proc
        proc = subprocess.Popen(
            [spec.command, *spec.args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        self._procs[name] = proc
        self._rpc(proc, "initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "Ana", "version": "1.0"}})
        return proc

    def _rpc(self, proc: subprocess.Popen, method: str, params: dict | None = None) -> dict:
        if proc.stdin is None or proc.stdout is None:
            return {}
        self._req_id += 1
        payload = {"jsonrpc": "2.0", "id": self._req_id, "method": method, "params": params or {}}
        proc.stdin.write(json.dumps(payload) + "\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        if not line:
            return {}
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            return {}

    def list_tools(self, server_name: str) -> list[dict]:
        with self._lock:
            proc = self._ensure_server(server_name)
            if proc is None:
                return []
            resp = self._rpc(proc, "tools/list", {})
            return list((resp.get("result") or {}).get("tools") or [])

    def call_tool(self, server_name: str, tool_name: str, arguments: dict | None = None) -> str:
        with self._lock:
            proc = self._ensure_server(server_name)
            if proc is None:
                return f"MCP server '{server_name}' is not configured."
            resp = self._rpc(proc, "tools/call", {"name": tool_name, "arguments": arguments or {}})
            result = resp.get("result") or {}
            content = result.get("content") or []
            texts = [str(c.get("text", "")) for c in content if isinstance(c, dict) and c.get("text")]
            return "\n".join(texts).strip() or json.dumps(result)

    def shutdown(self) -> None:
        with self._lock:
            for proc in self._procs.values():
                try:
                    proc.terminate()
                except OSError:
                    pass
            self._procs.clear()
