"""One-click switcher between the local iterated 3dsmax-mcp checkout and the original install.

Usage:
    python switch_clients.py --local     # Point MCP client configs + skills to this checkout
    python switch_clients.py --restore   # Restore MCP client configs to Program Files install
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LAUNCHER = str(ROOT / "run_server.py")
RUNTIME_PY = r"C:\Program Files\3dsmax-mcp\runtime\python.exe"
BACKUP_DIR = ROOT / ".backups"


def _json_clients() -> list[tuple[str, Path]]:
    out: list[tuple[str, Path]] = []
    home = Path.home()
    appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    for label, path in (
        ("antigravity", home / ".gemini" / "config" / "mcp_config.json"),
        ("claude", appdata / "Claude" / "claude_desktop_config.json"),
        ("cursor", home / ".cursor" / "mcp.json"),
    ):
        if path.is_file():
            out.append((label, path))
    return out


def switch(to_local: bool) -> None:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    args_val = [LAUNCHER] if to_local else ["-m", "maxmcp.server"]

    for label, cfg_path in _json_clients():
        backup_file = BACKUP_DIR / f"{label}_{cfg_path.name}.bak"
        if not backup_file.exists():
            shutil.copy2(cfg_path, backup_file)
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        servers = data.setdefault("mcpServers", {})
        if "3dsmax-mcp" in servers:
            servers["3dsmax-mcp"] = {
                "command": RUNTIME_PY,
                "args": args_val,
            }
            cfg_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"[OK] Updated {label}: {cfg_path} -> {args_val}")

    # Sync skill markdown files
    src_skill = ROOT / "skills" / "3dsmax-mcp-dev" / "SKILL.md"
    for skill_dir in (
        Path.home() / ".agents" / "skills" / "3dsmax-mcp-dev",
        Path.home() / ".claude" / "skills" / "3dsmax-mcp-dev",
    ):
        if skill_dir.is_dir() and src_skill.is_file():
            shutil.copy2(src_skill, skill_dir / "SKILL.md")
            print(f"[OK] Synced SKILL.md -> {skill_dir / 'SKILL.md'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--local", action="store_true", help="Use this local checkout")
    group.add_argument("--restore", action="store_true", help="Restore default Program Files entry")
    ns = parser.parse_args()
    switch(to_local=ns.local)
