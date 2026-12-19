#!/usr/bin/env python3
"""Zero-dependency stdio MCP server (JSON-RPC 2.0) for AI 3D Director."""
import json
import struct
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List
import extra_tools
import artist_tools

ROOT = Path(__file__).resolve().parent.parent
RUN_SKILL = ROOT / "hub" / "run_skill.py"
DEFAULT_SCRIPT = ROOT / "godot_skills" / "auto_ground.gd"
MCP_CONFIG = ROOT / "mcp.json"

SERVER_INFO = {"name": "ai-3d-director", "version": "0.4.0"}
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
    {
        "name": "inspect_glb",
        "description": "Inspect nodes, meshes, and materials inside a .glb file without launching Godot.",
        "inputSchema": {
            "type": "object",
            "required": ["path"],
            "properties": {
                "path": {"type": "string"},
                "filter": {"type": "string", "default": ""},
                "limit": {"type": "integer", "default": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "list_scene_nodes",
        "description": "Parse a Godot .tscn file and list its nodes, types, and parents.",
        "inputSchema": {
            "type": "object",
            "required": ["scene_path"],
            "properties": {
                "scene_path": {"type": "string"},
                "filter": {"type": "string", "default": ""},
                "limit": {"type": "integer", "default": 60},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "blender_run_python",
        "description": "Run a Python script in headless Blender (--background).",
        "inputSchema": {
            "type": "object",
            "required": ["script"],
            "properties": {
                "script": {"type": "string"},
                "blend_file": {"type": "string", "default": ""},
                "args": {"type": "array", "items": {"type": "string"}, "default": []},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "git_status",
        "description": "Show branch, latest commit, and modified/untracked files for a git repo.",
        "inputSchema": {
            "type": "object",
            "required": ["repo_path"],
            "properties": {"repo_path": {"type": "string"}},
            "additionalProperties": False,
        },
    },
]


TOOLS.extend(extra_tools.EXTRA_TOOLS)
TOOLS.extend(artist_tools.ARTIST_TOOLS)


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
    if name == "inspect_glb":
        glb = Path(arguments["path"]).expanduser().resolve()
        if not glb.exists():
            return {"ok": False, "error": f"GLB not found: {glb}"}
        data = glb.read_bytes()
        if len(data) < 20 or data[:4] != b"glTF":
            return {"ok": False, "error": "Invalid GLB header"}
        chunk_len = struct.unpack_from("<I", data, 12)[0]
        j = json.loads(data[20:20 + chunk_len].decode("utf-8"))
        flt = str(arguments.get("filter", "")).lower()
        lim = int(arguments.get("limit", 50))
        nodes = [n.get("name", "") for n in j.get("nodes", [])]
        matched = [n for n in nodes if flt in n.lower()] if flt else nodes
        return {
            "ok": True,
            "path": str(glb),
            "size_mb": round(len(data) / (1024 * 1024), 2),
            "total_nodes": len(nodes),
            "total_meshes": len(j.get("meshes", [])),
            "total_materials": len(j.get("materials", [])),
            "matched_count": len(matched),
            "nodes": matched[:lim],
        }
    if name == "list_scene_nodes":
        import re
        sp = Path(arguments["scene_path"]).expanduser().resolve()
        if not sp.exists():
            return {"ok": False, "error": f"Scene not found: {sp}"}
        flt = str(arguments.get("filter", "")).lower()
        lim = int(arguments.get("limit", 60))
        pat = re.compile(r'^\[node name="([^"]+)"(?: type="([^"]+)")?(?: parent="([^"]+)")?')
        rows = []
        for line in sp.read_text(encoding="utf-8").splitlines():
            m = pat.match(line)
            if m:
                row = {"name": m.group(1), "type": m.group(2) or "Instance", "parent": m.group(3) or "."}
                if not flt or flt in row["name"].lower() or flt in row["type"].lower():
                    rows.append(row)
        return {"ok": True, "scene_path": str(sp), "count": len(rows), "nodes": rows[:lim]}
    if name == "blender_run_python":
        blender = shutil.which("blender")
        if not blender:
            return {"ok": False, "error": "blender binary not found"}
        cmd = [blender, "--background"]
        if arguments.get("blend_file"):
            cmd.append(str(Path(arguments["blend_file"]).expanduser().resolve()))
        cmd += ["--python", str(Path(arguments["script"]).expanduser().resolve())]
        if arguments.get("args"):
            cmd += ["--"] + [str(a) for a in arguments["args"]]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        return {"ok": proc.returncode == 0, "returncode": proc.returncode, "stdout_tail": proc.stdout[-1200:], "stderr_tail": proc.stderr[-800:]}
    if name == "git_status":
        repo = Path(arguments["repo_path"]).expanduser().resolve()
        if not repo.exists():
            return {"ok": False, "error": f"Repo not found: {repo}"}
        st = subprocess.run(["git", "status", "--short", "--branch"], cwd=repo, capture_output=True, text=True)
        lg = subprocess.run(["git", "log", "-n", "1", "--oneline"], cwd=repo, capture_output=True, text=True)
        return {"ok": st.returncode == 0, "status": st.stdout.strip(), "latest_commit": lg.stdout.strip()}
    artist = artist_tools.handle_artist_tool(name, arguments)
    if artist is not None:
        return artist
    extra = extra_tools.handle_extra_tool(name, arguments)
    if extra is not None:
        return extra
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
