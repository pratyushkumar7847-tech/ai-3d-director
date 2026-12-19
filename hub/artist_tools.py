#!/usr/bin/env python3
"""Pre-built Artist Tools for AI 3D Director v0.4.0."""
import json
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List

HUB_DIR = Path(__file__).resolve().parent
BLENDER_OPS = HUB_DIR / "blender_ops.py"
DIRECTOR_OPS = HUB_DIR / "director_ops.py"
ARTIST_ROOT = Path("/tmp/ai_3d_director_storyboard")

ARTIST_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "video_to_storyboard",
        "description": "Download a YouTube/local video and extract timed keyframe PNGs plus storyboard.json so the AI can inspect every shot.",
        "inputSchema": {
            "type": "object",
            "required": ["source"],
            "properties": {
                "source": {"type": "string"},
                "fps": {"type": "number", "default": 0.5},
                "max_frames": {"type": "integer", "default": 24},
                "width": {"type": "integer", "default": 640},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "blender_render_views",
        "description": "Render 4 diagnostic PNG views (front, right, top, iso) of any .glb/.gltf/.fbx/.obj/.blend via headless Blender.",
        "inputSchema": {
            "type": "object",
            "required": ["source", "out_dir"],
            "properties": {
                "source": {"type": "string"},
                "out_dir": {"type": "string"},
                "size": {"type": "integer", "default": 512},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "camera_shot_builder",
        "description": "Add a pre-built cinematic camera (establishing, closeup, side_profile, insert_topdown, orbit, dolly) with Track-To and DoF.",
        "inputSchema": {
            "type": "object",
            "required": ["source", "out_blend"],
            "properties": {
                "source": {"type": "string"},
                "out_blend": {"type": "string"},
                "shot": {"type": "string", "default": "establishing"},
                "lens": {"type": "number"},
                "fstop": {"type": "number", "default": 2.8},
                "frames": {"type": "integer", "default": 90},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "apply_anime_shader_outline",
        "description": "Apply a #241C28 inverted-hull solidified outline and sun lighting to all meshes and save a .blend file.",
        "inputSchema": {
            "type": "object",
            "required": ["source", "out_blend"],
            "properties": {
                "source": {"type": "string"},
                "out_blend": {"type": "string"},
                "outline_thickness": {"type": "number", "default": 0.015},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "apply_pose_and_anim",
        "description": "Attach a .bvh animation or a pre-built motion preset (idle_breathe, nod, turn_look, wave) and save a .blend file.",
        "inputSchema": {
            "type": "object",
            "required": ["source", "out_blend"],
            "properties": {
                "source": {"type": "string"},
                "out_blend": {"type": "string"},
                "bvh_path": {"type": "string"},
                "preset": {"type": "string", "default": "idle_breathe"},
                "frames": {"type": "integer", "default": 60},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "build_village_from_layout",
        "description": "Build a stylized anime village blockout (ground, road, houses, sakura/green trees, sun) from a JSON layout.",
        "inputSchema": {
            "type": "object",
            "required": ["out_blend"],
            "properties": {
                "out_blend": {"type": "string"},
                "layout": {"type": "object"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "render_animation_mp4",
        "description": "Render an active camera timeline from a .blend file into an H.264 MP4 via headless Blender EEVEE + ffmpeg.",
        "inputSchema": {
            "type": "object",
            "required": ["source", "out_mp4"],
            "properties": {
                "source": {"type": "string"},
                "out_mp4": {"type": "string"},
                "fps": {"type": "integer", "default": 12},
                "width": {"type": "integer", "default": 480},
                "height": {"type": "integer", "default": 270},
                "frames": {"type": "integer", "default": 24},
            },
            "additionalProperties": False,
        },
    },
]


def _slug(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", text).strip("_")
    return (clean[-36:] or "video")


def _run_blender_op(cfg: Dict[str, Any]) -> Dict[str, Any]:
    cmd = ["blender", "--background", "--python", str(BLENDER_OPS), "--", json.dumps(cfg)]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    for line in reversed(res.stdout.splitlines()):
        if line.startswith("AI3D_RESULT:"):
            return json.loads(line[len("AI3D_RESULT:"):])
    return {"ok": False, "returncode": res.returncode, "stderr": res.stderr[-600:], "stdout": res.stdout[-400:]}


def _run_director_op(cfg: Dict[str, Any]) -> Dict[str, Any]:
    cmd = ["blender", "--background", "--python", str(DIRECTOR_OPS), "--", json.dumps(cfg)]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=360)
    for line in reversed(res.stdout.splitlines()):
        if line.startswith("AI3D_RESULT:"):
            return json.loads(line[len("AI3D_RESULT:"):])
    return {"ok": False, "returncode": res.returncode, "stderr": res.stderr[-600:], "stdout": res.stdout[-400:]}


def _video_to_storyboard(args: Dict[str, Any]) -> Dict[str, Any]:
    src = str(args["source"]).strip()
    fps = max(0.1, min(float(args.get("fps", 0.5)), 2.0))
    max_frames = max(1, min(int(args.get("max_frames", 24)), 60))
    width = max(240, min(int(args.get("width", 640)), 1280))

    out_dir = ARTIST_ROOT / _slug(src)
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob("frame_*.png"):
        old.unlink()

    meta: Dict[str, Any] = {"source": src}
    if src.startswith(("http://", "https://")):
        video_path = out_dir / "source.mp4"
        cmd = [
            "yt-dlp", "--no-playlist",
            "-f", "mp4[height<=480]/best[height<=480]/best",
            "--print-json", "-o", str(video_path), src,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if res.returncode != 0:
            return {"ok": False, "error": res.stderr[-500:] or "yt-dlp failed"}
        for line in res.stdout.splitlines():
            if line.startswith("{"):
                info = json.loads(line)
                meta.update({
                    "title": info.get("title"),
                    "duration": info.get("duration"),
                    "uploader": info.get("uploader"),
                    "width": info.get("width"),
                    "height": info.get("height"),
                })
                break
    else:
        video_path = Path(src).expanduser().resolve()
        if not video_path.is_file():
            return {"ok": False, "error": f"File not found: {video_path}"}

    ff_cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(video_path),
        "-vf", f"fps={fps},scale={width}:-2",
        "-frames:v", str(max_frames),
        str(frames_dir / "frame_%03d.png"),
    ]
    ff = subprocess.run(ff_cmd, capture_output=True, text=True, timeout=180)
    if ff.returncode != 0:
        return {"ok": False, "error": ff.stderr[-500:] or "ffmpeg failed"}

    frames = [
        {"index": idx + 1, "timestamp_s": round(idx / fps, 2), "path": str(fp)}
        for idx, fp in enumerate(sorted(frames_dir.glob("frame_*.png")))
    ]
    board = {
        "ok": True,
        "meta": meta,
        "video_path": str(video_path),
        "out_dir": str(out_dir),
        "fps": fps,
        "frame_count": len(frames),
        "frames": frames,
    }
    (out_dir / "storyboard.json").write_text(json.dumps(board, indent=2))
    return board


def handle_artist_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any] | None:
    if name == "video_to_storyboard":
        return _video_to_storyboard(args)
    if name == "blender_render_views":
        return _run_blender_op({"op": "render_views", **args})
    if name == "camera_shot_builder":
        return _run_blender_op({"op": "camera_shot", **args})
    if name == "apply_anime_shader_outline":
        return _run_blender_op({"op": "anime_shader", **args})
    if name == "apply_pose_and_anim":
        return _run_director_op({"op": "pose_anim", **args})
    if name == "build_village_from_layout":
        return _run_director_op({"op": "village_layout", **args})
    if name == "render_animation_mp4":
        return _run_director_op({"op": "render_mp4", **args})
    return None
