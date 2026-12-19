# AI 3D Director

Universal zero-dependency MCP bridge (JSON-RPC 2.0 over stdio) connecting AI coding agents with **Godot 4**, **Blender**, and **Git** repos.

## Tools (`hub/server.py` v0.2.0)
- `check_stack` — verify local binaries (`python3`, `node`, `npx`, `blender`, `godot`, `gh`, `git`) and `vendor/` repos.
- `list_mcp_servers` — list companion MCP servers from `mcp.json`.
- `ground_self_test` — run the 3 Go-Gate tests for `godot_skills/auto_ground.gd`.
- `ground_node` — snap a `Node3D` to ground surface (**dry-run by default**; `--auto-branch` when `apply=true`).
- `inspect_glb` — inspect nodes, meshes, materials, and size inside any `.glb` without launching Godot.
- `list_scene_nodes` — parse any Godot `.tscn` and list nodes, types, and parents.
- `blender_run_python` — run a Python script in headless Blender (`--background`).
- `git_status` — inspect branch, latest commit, and dirty files in any repo.

## Quick Test
```bash
printf '%s\n%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}' \
| python3 hub/server.py

cd ~/ai-3d-director
python3 - << 'EOF'
from pathlib import Path
Path("README.md").write_text("""# AI 3D Director

Zero-dependency stdio MCP bridge (JSON-RPC 2.0) for **Godot 4**, **Blender**, and **Git**.

## Tools (`hub/server.py` v0.2.0)
- `check_stack`, `list_mcp_servers`, `ground_self_test`, `ground_node` (dry-run default)
- `inspect_glb`, `list_scene_nodes`, `blender_run_python`, `git_status`

## License
MIT (`vendor/` is gitignored).
""", encoding="utf-8")
