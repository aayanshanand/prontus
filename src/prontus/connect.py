"""Give the AI apps already on this Mac fast hands: adds Prontus as an MCP server to each one found.

Uses each app's own command where it has one. A settings file is only edited when there is no command, after a backup, and a
file that cannot be read is left alone.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from prontus.machine import which


def _run(*command: str) -> bool:
    try:
        return subprocess.run(command, capture_output=True, timeout=60, cwd=Path.home()).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


@dataclass
class App:
    name: str
    here: Callable[[], bool]
    add: Callable[[str], str]


def _by_command(tool: str, check: list[str], add: Callable[[str], list[str]]) -> Callable[[str], str]:
    def go(prontus: str) -> str:
        binary = which(tool)
        if check and _run(binary, *check):
            return "already connected"
        return "connected" if _run(binary, *add(prontus)) else "did not accept it"
    return go


def _by_file(path: Path) -> Callable[[str], str]:
    def go(prontus: str) -> str:
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        try:
            data = json.loads(text) if text.strip() else {}
            servers = data.setdefault("mcpServers", {})
            if "prontus" in servers:
                return "already connected"
            servers["prontus"] = {"command": prontus, "args": ["mcp"]}
        except (ValueError, AttributeError, TypeError):
            return f"left alone, because {path.name} could not be read"
        if text:
            shutil.copy2(path, path.with_name(path.name + ".before-prontus"))  # keeps the file's permissions
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return "connected; restart it"
    return go


def apps(home: Path | None = None) -> list[App]:
    home = home or Path.home()
    support = home / "Library/Application Support"
    return [
        App("Claude Code", lambda: bool(which("claude")),
            _by_command("claude", ["mcp", "get", "prontus"],
                        lambda p: ["mcp", "add", "--scope", "user", "prontus", "--", p, "mcp"])),
        App("Claude desktop", (support / "Claude").is_dir, _by_file(support / "Claude/claude_desktop_config.json")),
        App("Codex (ChatGPT plan)", lambda: bool(which("codex")),
            _by_command("codex", ["mcp", "get", "prontus"], lambda p: ["mcp", "add", "prontus", "--", p, "mcp"])),
        App("Gemini CLI", lambda: bool(which("gemini")),
            _by_command("gemini", [], lambda p: ["mcp", "add", "--scope", "user", "prontus", p, "mcp"])),
        App("VS Code (Copilot)", lambda: bool(which("code")),
            _by_command("code", [], lambda p: ["--add-mcp", json.dumps({"name": "prontus", "command": p, "args": ["mcp"]})])),
        App("Cursor", (home / ".cursor").is_dir, _by_file(home / ".cursor/mcp.json")),
    ]


def connected(name: str, home: Path | None = None) -> bool:
    """Already set up, going by the settings file the app itself keeps."""
    home = home or Path.home()
    support = home / "Library/Application Support"
    where = {"Claude Code": home / ".claude.json", "Claude desktop": support / "Claude/claude_desktop_config.json",
             "Codex (ChatGPT plan)": home / ".codex/config.toml", "Gemini CLI": home / ".gemini/settings.json",
             "VS Code (Copilot)": support / "Code/User/mcp.json", "Cursor": home / ".cursor/mcp.json"}.get(name)
    try:
        text = where.read_text(encoding="utf-8") if where else ""
    except (OSError, UnicodeDecodeError):
        return False
    if name.startswith("Codex"):
        return "[mcp_servers.prontus]" in text
    try:
        data = json.loads(text)
    except ValueError:
        return False
    return isinstance(data, dict) and any("prontus" in (data.get(k) or {}) for k in ("mcpServers", "servers"))
