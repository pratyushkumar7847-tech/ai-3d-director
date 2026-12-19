#!/usr/bin/env python3
"""Zero-dependency stdio MCP server (JSON-RPC 2.0) for AI 3D Director."""
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
RUN_SKILL = ROOT / "hub" / "run_skill.py"
DEFAULT_SCRIPT = ROOT / "godot_skills" / "auto_ground.gd"
MCP_CONFIG = ROOT / "mcp.json"

SERVER_INFO = {"name": "ai-3d-director", "version": "0.1.0"}
PROTOCOL_VERSION = "2024-11-05"

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "check_stack",
        "description": "Check local CLI binaries and vendor MCP repositories.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "list_mcp_servers",
        "description": "List companion MCP servers configured in mcp.json.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "ground_self_test",
        "description": "Run the 3 Go-Gate self-tests for auto_ground.gd via Godot headless.",
        "inputSchema": {
            "type": "object",
            "properties": {"godot": {"type": "string", "default": "godot"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "ground_node",
        "description": "Snap a Node3D to the ground surface beneath it (dry-run by default).",
        "inputSchema": {
            "type": "object",
            "required": ["project", "scene", "node"],
            "properties": {
                "project": {"type": "string"},
                "scene": {"type": "string"},
                "node": {"type": "string"},
                "sink": {"type": "number", "default": 0.0},
                "margin": {"type": "number", "default": 0.25},
                "max_drop": {"type": "number", "default": 200.0},
                "wait_frames": {"type": "integer", "default": 3},
                "apply": {"type": "boolean", "default": False},
                "auto_branch": {"type": "boolean", "default": True},
                "godot": {"type": "string", "default": "godot"},
            },
            "additionalProperties": False,
        },
    },
]


def _run_skill(args: List[str]) -> Dict[str, Any]:
    proc = subprocess.run([sys.executable, str(RUN_SKILL)] + args, capture_output=True, text=True)
    text = proc.stdout.strip()
    try:
        return json.loads(text) if text else {"ok": False, "returncode": proc.returncode, "stderr": proc.stderr[-800:]}
    except json.JSONDecodeError:
        return {"ok": False, "returncode": proc.returncode, "stdout_tail": text[-800:], "stderr_tail": proc.stderr[-800:]}


def _call_tool(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    if name == "check_stack":
        bins = ["python3", "node", "npx", "blender", "godot", "gh", "git"]
        vendor_dir = ROOT / "vendor"
        vendors = sorted(p.name for p in vendor_dir.iterdir() if p.is_dir()) if vendor_dir.exists() else []
        return {
            "ok": True,
            "root": str(ROOT),
            "binaries": {b: shutil.which(b) is not None for b in bins},
            "vendor_repos": vendors,
        }
    if name == "list_mcp_servers":
        if not MCP_CONFIG.exists():
            return {"ok": False, "error": "mcp.json not found"}
        cfg = json.loads(MCP_CONFIG.read_text(encoding="utf-8"))
        return {"ok": True, "mcpServers": cfg.get("mcpServers", {})}
    if name == "ground_self_test":
        return _run_skill([
            "--self-test",
            "--script", str(DEFAULT_SCRIPT),
            "--godot", str(arguments.get("godot", "godot")),
        ])
    if name == "ground_node":
        cmd = [
            "--project", str(arguments["project"]),
            "--scene", str(arguments["scene"]),
            "--node", str(arguments["node"]),
            "--script", str(DEFAULT_SCRIPT),
            "--sink", str(arguments.get("sink", 0.0)),
            "--margin", str(arguments.get("margin", 0.25)),
            "--max-drop", str(arguments.get("max_drop", 200.0)),
            "--wait-frames", str(arguments.get("wait_frames", 3)),
            "--godot", str(arguments.get("godot", "godot")),
        ]
        if arguments.get("apply", False):
            cmd.append("--apply")
            if arguments.get("auto_branch", True):
                cmd.append("--auto-branch")
        return _run_skill(cmd)
    raise ValueError(f"Unknown tool: {name}")


def _send(obj: Dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        msg_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if msg_id is None:
            continue  # notification (e.g., notifications/initialized)
        try:
            if method == "initialize":
                result = {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": SERVER_INFO,
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                payload = _call_tool(params.get("name", ""), params.get("arguments") or {})
                result = {
                    "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                    "isError": not bool(payload.get("ok", True)),
                }
            else:
                _send({"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})
                continue
            _send({"jsonrpc": "2.0", "id": msg_id, "result": result})
        except Exception as exc:
            _send({"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": str(exc)}})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
