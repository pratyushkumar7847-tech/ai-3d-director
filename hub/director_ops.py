#!/usr/bin/env python3
"""Pre-built Blender 5.0.1 director operations for AI 3D Director v0.5.0."""
import json
import math
import subprocess
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def _pick_engine(scene):
    ids = [i.identifier for i in scene.render.bl_rna.properties["engine"].enum_items]
    for pref in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "BLENDER_WORKBENCH"):
        if pref in ids:
            scene.render.engine = pref
            return pref
    return scene.render.engine


def _load_source(src: str):
    p = Path(src).expanduser().resolve()
    if p.suffix.lower() == ".blend":
        bpy.ops.wm.open_mainfile(filepath=str(p))
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if p.suffix.lower() in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=str(p))
    elif p.suffix.lower() == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(p))
    elif p.suffix.lower() == ".obj":
        bpy.ops.wm.obj_import(filepath=str(p))
    else:
        raise ValueError(f"Unsupported format: {p.suffix}")


def _mat(name: str, rgba):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = 0.85
    return m


def op_pose_anim(cfg: dict) -> dict:
    _load_source(cfg["source"])
    scene = bpy.context.scene
    frames = max(12, int(cfg.get("frames", 60)))
    scene.frame_start, scene.frame_end = 1, frames
    bvh_path = cfg.get("bvh_path")
    mode = cfg.get("preset", "idle_breathe")

    if bvh_path:
        bpy.ops.import_anim.bvh(filepath=str(Path(bvh_path).expanduser().resolve()))
        applied = f"bvh:{Path(bvh_path).name}"
    else:
        targets = [o for o in scene.objects if o.type in ("ARMATURE", "MESH")]
        if not targets:
            return {"ok": False, "error": "No mesh or armature found"}
        obj = targets[0]
        base_loc = obj.location.copy()
        base_rot = obj.rotation_euler.copy()
        for f, phase in ((1, 0.0), (frames // 2, 1.0), (frames, 0.0)):
            scene.frame_set(f)
            if mode == "idle_breathe":
                obj.location.z = base_loc.z + 0.06 * phase
                obj.keyframe_insert(data_path="location", frame=f)
            elif mode == "nod":
                obj.rotation_euler.x = base_rot.x + math.radians(12) * phase
                obj.keyframe_insert(data_path="rotation_euler", frame=f)
            elif mode == "turn_look":
                obj.rotation_euler.z = base_rot.z + math.radians(28) * phase
                obj.keyframe_insert(data_path="rotation_euler", frame=f)
            elif mode == "wave":
                obj.rotation_euler.y = base_rot.y + math.radians(18) * phase
                obj.keyframe_insert(data_path="rotation_euler", frame=f)
        applied = f"preset:{mode}"

    out_blend = Path(cfg["out_blend"]).expanduser().resolve()
    out_blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))
    return {"ok": True, "applied": applied, "frames": frames, "out_blend": str(out_blend)}


def op_village_layout(cfg: dict) -> dict:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    layout = cfg.get("layout") or {}
    grid_size = float(layout.get("size", 40.0))
    houses = layout.get("houses", [
        {"x": -6, "y": -4, "w": 4, "d": 3.5, "h": 2.8, "rot": 0},
        {"x": 6, "y": -3, "w": 4.5, "d": 3.5, "h": 3.0, "rot": 15},
        {"x": 0, "y": 7, "w": 5.5, "d": 4.0, "h": 3.4, "rot": -8},
    ])
    trees = layout.get("trees", [
        {"x": -11, "y": 3, "pink": True},
        {"x": 11, "y": 4, "pink": True},
        {"x": -4, "y": 12, "pink": False},
        {"x": 9, "y": -9, "pink": False},
    ])

    m_ground = _mat("Anime_Grass", (0.28, 0.56, 0.29, 1.0))
    m_road = _mat("Anime_Road", (0.58, 0.53, 0.45, 1.0))
    m_wall = _mat("Anime_Wall", (0.94, 0.90, 0.80, 1.0))
    m_roof = _mat("Anime_Roof", (0.16, 0.25, 0.42, 1.0))
    m_trunk = _mat("Anime_Trunk", (0.30, 0.20, 0.14, 1.0))
    m_sakura = _mat("Anime_Sakura", (0.96, 0.62, 0.74, 1.0))
    m_leaf = _mat("Anime_Leaf", (0.18, 0.46, 0.24, 1.0))

    bpy.ops.mesh.primitive_plane_add(size=grid_size, location=(0, 0, 0))
    ground = bpy.context.active_object
    ground.name = "Village_Ground"
    ground.data.materials.append(m_ground)

    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0.02))
    road = bpy.context.active_object
    road.name = "Village_MainRoad"
    road.scale = (3.6, grid_size * 0.9, 1.0)
    road.data.materials.append(m_road)

    for i, h in enumerate(houses, 1):
        x, y = float(h["x"]), float(h["y"])
        w, d, ht = float(h.get("w", 4)), float(h.get("d", 3.5)), float(h.get("h", 2.8))
        rot = math.radians(float(h.get("rot", 0)))
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, ht * 0.5))
        body = bpy.context.active_object
        body.name = f"House_{i:02d}_Body"
        body.scale = (w, d, ht)
        body.rotation_euler.z = rot
        body.data.materials.append(m_wall)
        bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=max(w, d) * 0.78, depth=1.8, location=(x, y, ht + 0.9))
        roof = bpy.context.active_object
        roof.name = f"House_{i:02d}_Roof"
        roof.rotation_euler.z = rot + math.pi * 0.25
        roof.data.materials.append(m_roof)

    for i, t in enumerate(trees, 1):
        x, y = float(t["x"]), float(t["y"])
        bpy.ops.mesh.primitive_cylinder_add(radius=0.28, depth=2.6, location=(x, y, 1.3))
        tr = bpy.context.active_object
        tr.name = f"Tree_{i:02d}_Trunk"
        tr.data.materials.append(m_trunk)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.9, location=(x, y, 3.2))
        cr = bpy.context.active_object
        cr.name = f"Tree_{i:02d}_Canopy"
        cr.data.materials.append(m_sakura if t.get("pink") else m_leaf)

    bpy.ops.object.light_add(type="SUN", location=(14, -12, 22))
    sun = bpy.context.active_object
    sun.data.energy = 3.2
    sun.rotation_euler = (math.radians(48), 0, math.radians(38))

    out_blend = Path(cfg["out_blend"]).expanduser().resolve()
    out_blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))
    return {"ok": True, "houses": len(houses), "trees": len(trees), "out_blend": str(out_blend)}


def op_render_mp4(cfg: dict) -> dict:
    _load_source(cfg["source"])
    scene = bpy.context.scene
    engine = _pick_engine(scene)
    if scene.camera is None:
        return {"ok": False, "error": "No active camera in scene"}

    fps = max(12, min(int(cfg.get("fps", 24)), 30))
    width = max(320, min(int(cfg.get("width", 640)), 1280))
    height = max(240, min(int(cfg.get("height", 360)), 720))
    frames = max(6, min(int(cfg.get("frames", 48)), 180))
    out_mp4 = Path(cfg["out_mp4"]).expanduser().resolve()
    frames_dir = out_mp4.parent / f"{out_mp4.stem}_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob("f_*.png"):
        old.unlink()

    scene.frame_start = 1
    scene.frame_end = frames
    scene.render.fps = fps
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(frames_dir / "f_")
    bpy.ops.render.render(animation=True)

    ff = subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-framerate", str(fps),
        "-i", str(frames_dir / "f_%04d.png"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(out_mp4),
    ], capture_output=True, text=True, timeout=180)
    if ff.returncode != 0:
        return {"ok": False, "error": ff.stderr[-500:] or "ffmpeg failed"}
    return {"ok": True, "engine": engine, "frames": frames, "fps": fps, "out_mp4": str(out_mp4)}


def main():
    cfg = json.loads(sys.argv[sys.argv.index("--") + 1])
    handlers = {
        "pose_anim": op_pose_anim,
        "village_layout": op_village_layout,
        "render_mp4": op_render_mp4,
    }
    print("AI3D_RESULT:" + json.dumps(handlers[cfg["op"]](cfg)))


if __name__ == "__main__":
    main()
