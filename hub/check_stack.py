#!/usr/bin/env python3
import json, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXPECTED = [
    "blender-mcp-server",
    "coding-solo-godot-mcp",
    "mcp-python-sdk",
    "npgamedev-godot-mcp-server",
    "npgamedev-godot-mcp-toolkit",
    "open-godot-mcp",
    "tomyud1-godot-mcp",
]

repos = {}
for name in EXPECTED:
    d = ROOT / "vendor" / name
    lic = next(iter(sorted(d.glob("LICENSE*"))), None) if d.exists() else None
    repos[name] = {
        "present": d.exists(),
        "license": lic.read_text(errors="ignore").splitlines()[0].strip() if lic else "",
    }

bins = {b: shutil.which(b) is not None for b in ["python3", "node", "npx", "blender", "godot", "gh", "git"]}
print(json.dumps({"repos": repos, "binaries": bins}, indent=2))
