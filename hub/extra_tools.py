#!/usr/bin/env python3
"""Extended Godot, Blender, File, and GitHub CI tools for AI 3D Director."""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List

EXTRA_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "read_file",
        "description": "Read a text file (.gd, .tscn, .py, .yml, .json, .md) with line range.",
        "inputSchema": {
            "type": "object",
            "required": ["path"],
            "properties": {
                "path": {"type": "string"},
                "start_line": {"type": "integer", "default": 1},
                "end_line": {"type": "integer", "default": 200},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "write_file",
        "description": "Write or update a text file cleanly (creates .bak backup by default).",
        "inputSchema": {
            "type": "object",
            "required": ["path", "content"],
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
                "backup": {"type": "boolean", "default": True},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "search_code",
        "description": "Search text/regex across a project directory.",
        "inputSchema": {
            "type": "object",
            "required": ["repo_path", "query"],
            "properties": {
                "repo_path": {"type": "string"},
                "query": {"type": "string"},
                "limit": {"type": "integer", "default": 40},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "github_ci_status",
        "description": "List recent GitHub Actions runs for a repo (owner/name).",
        "inputSchema": {
            "type": "object",
            "required": ["repo"],
            "properties": {
                "repo": {"type": "string"},
                "limit": {"type": "integer", "default": 5},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "github_ci_trigger",
        "description": "Trigger a GitHub Actions workflow dispatch on a repo.",
        "inputSchema": {
            "type": "object",
            "required": ["repo", "workflow"],
            "properties": {
                "repo": {"type": "string"},
                "workflow": {"type": "string"},
                "ref": {"type": "string", "default": "main"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "blender_inspect_glb",
        "description": "Use headless Blender to inspect mesh verts, tris, UVs, and bounds of a .glb.",
        "inputSchema": {
            "type": "object",
            "required": ["glb_path"],
            "properties": {"glb_path": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "blender_weld_and_decimate",
        "description": "Weld UV/vertex seams and optionally decimate a .glb using headless Blender.",
        "inputSchema": {
            "type": "object",
            "required": ["input_glb", "output_glb"],
            "properties": {
                "input_glb": {"type": "string"},
                "output_glb": {"type": "string"},
                "merge_dist": {"type": "number", "default": 0.001},
                "ratio": {"type": "number", "default": 1.0},
            },
            "additionalProperties": False,
        },
    },
]



ALLOWED_ROOTS = [
    Path(__file__).resolve().parent.parent,
    Path.home() / "anime-wilds-nine-seals",
]

def _is_allowed_path(target: Path) -> bool:
    return any(target == r or r in target.parents for r in ALLOWED_ROOTS)


def _run_blender_py(code: str) -> Dict[str, Any]:
    blender = shutil.which("blender")
    if not blender:
        return {"ok": False, "error": "blender binary not found"}
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(code)
        script_path = Path(tf.name)
    try:
        proc = subprocess.run([blender, "--background", "--factory-startup", "--python", str(script_path)], capture_output=True, text=True)
        for line in reversed(proc.stdout.splitlines()):
            if line.startswith("BLENDER_JSON:"):
                return json.loads(line.split("BLENDER_JSON:", 1)[1].strip())
        return {"ok": proc.returncode == 0, "returncode": proc.returncode, "stdout_tail": proc.stdout[-1000:], "stderr_tail": proc.stderr[-800:]}
    finally:
        script_path.unlink(missing_ok=True)


def handle_extra_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any] | None:
    if name == "read_file":
        p = Path(args["path"]).expanduser().resolve()
        if not _is_allowed_path(p):
            return {"ok": False, "error": f"Path outside allowed roots: {p}"}
        if not p.exists():
            return {"ok": False, "error": f"File not found: {p}"}
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        s = max(1, int(args.get("start_line", 1)))
        e = min(len(lines), int(args.get("end_line", 200)))
        snippet = "\n".join(f"{i}: {lines[i-1]}" for i in range(s, e + 1))
        return {"ok": True, "path": str(p), "total_lines": len(lines), "range": f"{s}-{e}", "content": snippet}

    if name == "write_file":
        p = Path(args["path"]).expanduser().resolve()
        if not _is_allowed_path(p):
            return {"ok": False, "error": f"Path outside allowed roots: {p}"}
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists() and args.get("backup", True):
            shutil.copy2(p, str(p) + ".bak")
        p.write_text(str(args["content"]), encoding="utf-8")
        return {"ok": True, "path": str(p), "bytes": p.stat().st_size, "backup": bool(args.get("backup", True))}

    if name == "search_code":
        root = Path(args["repo_path"]).expanduser().resolve()
        if not root.exists():
            return {"ok": False, "error": f"Path not found: {root}"}
        pat = re.compile(str(args["query"]), re.IGNORECASE)
        lim = int(args.get("limit", 40))
        exts = {".gd", ".tscn", ".tres", ".py", ".yml", ".yaml", ".json", ".md", ".gdshader", ".cfg"}
        hits: List[str] = []
        for f in root.rglob("*"):
            if not f.is_file() or f.suffix.lower() not in exts or ".git" in f.parts or "vendor" in f.parts:
                continue
            try:
                for idx, line in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                    if pat.search(line):
                        hits.append(f"{f.relative_to(root)}:{idx}: {line.strip()[:160]}")
                        if len(hits) >= lim:
                            return {"ok": True, "query": args["query"], "truncated": True, "matches": hits}
            except OSError:
                continue
        return {"ok": True, "query": args["query"], "truncated": False, "matches": hits}

    if name == "github_ci_status":
        gh = shutil.which("gh")
        if not gh:
            return {"ok": False, "error": "gh CLI not found"}
        proc = subprocess.run([
            gh, "run", "list", "-R", str(args["repo"]), "-L", str(args.get("limit", 5)),
            "--json", "databaseId,displayTitle,status,conclusion,workflowName,createdAt"
        ], capture_output=True, text=True)
        if proc.returncode != 0:
            return {"ok": False, "error": proc.stderr.strip()}
        return {"ok": True, "runs": json.loads(proc.stdout or "[]")}

    if name == "github_ci_trigger":
        gh = shutil.which("gh")
        if not gh:
            return {"ok": False, "error": "gh CLI not found"}
        proc = subprocess.run([
            gh, "workflow", "run", str(args["workflow"]),
            "-R", str(args["repo"]), "--ref", str(args.get("ref", "main"))
        ], capture_output=True, text=True)
        return {"ok": proc.returncode == 0, "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}

    if name == "blender_inspect_glb":
        glb = str(Path(args["glb_path"]).expanduser().resolve())
        code = f"""
import bpy, json
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath={json.dumps(glb)})
meshes = []
for obj in bpy.data.objects:
    if obj.type == 'MESH':
        me = obj.data
        tris = sum(max(0, len(p.vertices) - 2) for p in me.polygons)
        meshes.append({{"name": obj.name, "verts": len(me.vertices), "tris": tris, "uvs": [u.name for u in me.uv_layers]}})
print("BLENDER_JSON:" + json.dumps({{"ok": True, "mesh_count": len(meshes), "meshes": meshes[:40]}}))
"""
        return _run_blender_py(code)

    if name == "blender_weld_and_decimate":
        inp = str(Path(args["input_glb"]).expanduser().resolve())
        out = str(Path(args["output_glb"]).expanduser().resolve())
        dist = float(args.get("merge_dist", 0.001))
        ratio = float(args.get("ratio", 1.0))
        code = f"""
import bpy, bmesh, json
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath={json.dumps(inp)})
welded = 0
for obj in bpy.data.objects:
    if obj.type == 'MESH':
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        before = len(bm.verts)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist={dist})
        welded += max(0, before - len(bm.verts))
        bm.to_mesh(obj.data)
        bm.free()
        if {ratio} < 0.999:
            mod = obj.modifiers.new("Decimate", 'DECIMATE')
            mod.ratio = {ratio}
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.modifier_apply(modifier=mod.name)
bpy.ops.export_scene.gltf(filepath={json.dumps(out)}, export_format='GLB')
print("BLENDER_JSON:" + json.dumps({{"ok": True, "output": {json.dumps(out)}, "verts_welded": welded, "ratio": {ratio}}}))
"""
        return _run_blender_py(code)

    return None
