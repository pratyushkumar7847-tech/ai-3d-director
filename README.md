# AI 3D Director

Zero-dependency stdio MCP bridge (JSON-RPC 2.0) connecting AI agents with **Godot 4**, **Blender**, and **Git**.

## Tools (`hub/server.py` v0.2.0)
- `check_stack` — verify local binaries and `vendor/` repos
- `list_mcp_servers` — list companion MCP servers from `mcp.json`
- `ground_self_test` — run the 3 Go-Gate tests for `godot_skills/auto_ground.gd`
- `ground_node` — snap a `Node3D` to ground (**dry-run by default**; `--auto-branch` when `apply=true`)
- `inspect_glb` — inspect nodes, meshes, materials, and size in any `.glb`
- `list_scene_nodes` — parse any Godot `.tscn` and list nodes, types, and parents
- `blender_run_python` — run a Python script in headless Blender
- `git_status` — show branch, latest commit, and dirty files

## Quick Test
```bash
printf '%s\n%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}' | python3 hub/server.py
```

## License
MIT (`vendor/` is gitignored and keeps upstream licenses).
