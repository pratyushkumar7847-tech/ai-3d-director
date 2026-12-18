#!/usr/bin/env python3
import argparse, datetime as dt, json, shutil, subprocess
from pathlib import Path

def extract_json(stdout: str):
    for line in reversed(stdout.splitlines()):
        if line.startswith("AUTO_GROUND_JSON:"):
            return json.loads(line.split("AUTO_GROUND_JSON:", 1)[1].strip())
    return None

def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--godot", default="godot")
    p.add_argument("--script", default="godot_skills/auto_ground.gd")
    p.add_argument("--project", default="")
    p.add_argument("--scene", default="")
    p.add_argument("--node", default="")
    p.add_argument("--sink", type=float, default=0.0)
    p.add_argument("--margin", type=float, default=0.25)
    p.add_argument("--max-drop", type=float, default=200.0)
    p.add_argument("--wait-frames", type=int, default=3)
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--auto-branch", action="store_true")
    a = p.parse_args()
    godot = shutil.which(a.godot) or a.godot
    script = Path(a.script).resolve()
    branch = ""
    if a.apply and a.auto_branch and a.project:
        branch = f"ai-ground/{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        subprocess.run(["git", "checkout", "-b", branch], cwd=Path(a.project).resolve(), check=True)
    cmd = [godot, "--headless"]
    if a.project:
        cmd += ["--path", str(Path(a.project).resolve())]
    cmd += ["-s", str(script), "--"]
    if a.self_test:
        cmd.append("--self-test")
    else:
        cmd += ["--scene", a.scene, "--node", a.node, "--sink", str(a.sink), "--margin", str(a.margin), "--max-drop", str(a.max_drop), "--wait-frames", str(a.wait_frames)]
        if a.apply:
            cmd.append("--apply")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    data = extract_json(proc.stdout)
    if data is None:
        print(json.dumps({"ok": False, "returncode": proc.returncode, "stdout_tail": proc.stdout[-800:], "stderr_tail": proc.stderr[-800:]}, indent=2))
        return proc.returncode or 1
    if branch:
        data["safety_branch"] = branch
    print(json.dumps(data, indent=2))
    return 0 if proc.returncode == 0 else proc.returncode

if __name__ == "__main__":
    raise SystemExit(main())
