#!/usr/bin/env python3
"""Headless Blender 5.0.1 pre-built artist operations (no raw AI scripting)."""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def _pick_engine(scene):
    ids = [i.identifier for i in scene.render.bl_rna.properties["engine"].enum_items]
    if "CYCLES" in ids:
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = 16
        scene.cycles.use_denoising = False
        return "CYCLES"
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


def _bounds():
    pts = []
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH":
            for corner in obj.bound_box:
                pts.append(obj.matrix_world @ Vector(corner))
    if not pts:
        return Vector((0, 0, 0)), Vector((1, 1, 1)), 2.0
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    center = (mn + mx) * 0.5
    size = mx - mn
    radius = max(size.length * 0.5, 0.5)
    return center, size, radius


def _look_at(cam, target: Vector):
    direction = target - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def _ensure_sun(center: Vector):
    if any(o.type == "LIGHT" for o in bpy.context.scene.objects):
        return
    bpy.ops.object.light_add(type="SUN", location=(center.x + 5, center.y - 5, center.z + 8))
    sun = bpy.context.active_object
    sun.data.energy = 3.0
    _look_at(sun, center)


def op_render_views(cfg: dict) -> dict:
    _load_source(cfg["source"])
    scene = bpy.context.scene
    engine = _pick_engine(scene)
    size = int(cfg.get("size", 512))
    out_dir = Path(cfg["out_dir"]).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    center, _, radius = _bounds()
    dist = radius * 2.8
    _ensure_sun(center)

    bpy.ops.object.camera_add()
    cam = bpy.context.active_object
    scene.camera = cam
    scene.render.resolution_x = size
    scene.render.resolution_y = size
    scene.render.image_settings.file_format = "PNG"

    angles = {
        "front": Vector((0, -dist, 0.25 * radius)),
        "right": Vector((dist, 0, 0.25 * radius)),
        "top": Vector((0, -0.01, dist * 1.15)),
        "iso": Vector((dist * 0.72, -dist * 0.72, dist * 0.55)),
    }
    paths = {}
    for name, offset in angles.items():
        cam.location = center + offset
        _look_at(cam, center)
        fp = out_dir / f"{name}.png"
        scene.render.filepath = str(fp)
        bpy.ops.render.render(write_still=True)
        paths[name] = str(fp)
    return {"ok": True, "engine": engine, "views": paths, "center": list(center), "radius": round(radius, 3)}


def op_camera_shot(cfg: dict) -> dict:
    _load_source(cfg["source"])
    scene = bpy.context.scene
    center, _, radius = _bounds()
    shot = cfg.get("shot", "establishing")
    fstop = float(cfg.get("fstop", 2.8))
    lens = float(cfg.get("lens", 50.0))

    target = bpy.data.objects.new(f"TGT_{shot}", None)
    scene.collection.objects.link(target)
    target.location = center

    bpy.ops.object.camera_add()
    cam = bpy.context.active_object
    cam.name = f"CAM_{shot}"
    cam.data.lens = lens
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = target
    cam.data.dof.aperture_fstop = fstop
    c = cam.constraints.new(type="TRACK_TO")
    c.target = target
    c.track_axis = "TRACK_NEGATIVE_Z"
    c.up_axis = "UP_Y"

    dist = radius * (1.5 if shot == "closeup" else 2.8)
    presets = {
        "establishing": (Vector((dist * 0.8, -dist, radius * 0.65)), 28.0),
        "closeup": (Vector((0.25 * radius, -dist, radius * 0.25)), 85.0),
        "side_profile": (Vector((dist, 0, radius * 0.2)), 50.0),
        "insert_topdown": (Vector((0, -dist * 0.25, dist * 1.1)), 50.0),
        "orbit": (Vector((dist, 0, radius * 0.45)), 35.0),
        "dolly": (Vector((0, -dist * 1.4, radius * 0.35)), 40.0),
    }
    offset, default_lens = presets.get(shot, presets["establishing"])
    cam.data.lens = float(cfg.get("lens", default_lens))
    cam.location = center + offset
    scene.camera = cam

    if shot in ("orbit", "dolly"):
        scene.frame_start, scene.frame_end = 1, int(cfg.get("frames", 90))
        cam.keyframe_insert(data_path="location", frame=1)
        if shot == "orbit":
            cam.location = center + Vector((-dist, 0, radius * 0.45))
        else:
            cam.location = center + Vector((0, -dist * 0.75, radius * 0.3))
        cam.keyframe_insert(data_path="location", frame=scene.frame_end)

    out_blend = Path(cfg["out_blend"]).expanduser().resolve()
    out_blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))
    return {"ok": True, "shot": shot, "camera": cam.name, "lens": cam.data.lens, "out_blend": str(out_blend)}


def op_anime_shader(cfg: dict) -> dict:
    _load_source(cfg["source"])
    outline_thick = float(cfg.get("outline_thickness", 0.015))
    out_mat = bpy.data.materials.new("AI_Anime_Outline")
    out_mat.use_nodes = True
    out_mat.use_backface_culling = True
    bsdf = out_mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.141, 0.110, 0.157, 1.0)  # #241C28
        bsdf.inputs["Roughness"].default_value = 1.0

    styled = 0
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        if out_mat.name not in [m.name for m in obj.data.materials if m]:
            obj.data.materials.append(out_mat)
        mod = obj.modifiers.new("AI_Outline", type="SOLIDIFY")
        mod.thickness = outline_thick
        mod.offset = 1.0
        mod.use_flip_normals = True
        mod.material_offset = len(obj.data.materials) - 1
        styled += 1

    center, _, _ = _bounds()
    _ensure_sun(center)
    out_blend = Path(cfg["out_blend"]).expanduser().resolve()
    out_blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))
    return {"ok": True, "styled_meshes": styled, "outline_color": "#241C28", "out_blend": str(out_blend)}


def main():
    cfg = json.loads(sys.argv[sys.argv.index("--") + 1])
    op = cfg["op"]
    handlers = {
        "render_views": op_render_views,
        "camera_shot": op_camera_shot,
        "anime_shader": op_anime_shader,
    }
    print("AI3D_RESULT:" + json.dumps(handlers[op](cfg)))


if __name__ == "__main__":
    main()
