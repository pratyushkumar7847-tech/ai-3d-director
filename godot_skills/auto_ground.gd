extends SceneTree

const EPSILON := 0.05

func _init() -> void:
	call_deferred("_run")

func _parse_args() -> Dictionary:
	var cfg := {
		"self_test": false,
		"scene": "",
		"node": "",
		"sink": 0.0,
		"margin": 0.25,
		"max_drop": 200.0,
		"wait_frames": 3,
		"apply": false,
	}
	var args := OS.get_cmdline_user_args()
	var i := 0
	while i < args.size():
		var a := args[i]
		if a == "--self-test":
			cfg["self_test"] = true
		elif a == "--apply":
			cfg["apply"] = true
		elif a == "--scene" and i + 1 < args.size():
			cfg["scene"] = args[i + 1]; i += 1
		elif a == "--node" and i + 1 < args.size():
			cfg["node"] = args[i + 1]; i += 1
		elif a == "--sink" and i + 1 < args.size():
			cfg["sink"] = float(args[i + 1]); i += 1
		elif a == "--margin" and i + 1 < args.size():
			cfg["margin"] = float(args[i + 1]); i += 1
		elif a == "--max-drop" and i + 1 < args.size():
			cfg["max_drop"] = float(args[i + 1]); i += 1
		elif a == "--wait-frames" and i + 1 < args.size():
			cfg["wait_frames"] = max(1, int(args[i + 1])); i += 1
		i += 1
	return cfg

func _wait_physics(frames: int) -> void:
	for _f in range(frames):
		await physics_frame

func _collect_exclude_rids(node: Node, out: Array[RID]) -> void:
	if node is CollisionObject3D:
		out.append((node as CollisionObject3D).get_rid())
	for child in node.get_children():
		_collect_exclude_rids(child, out)

func _compute_world_bottom_y(node: Node3D) -> float:
	var has_bounds := false
	var min_y := 0.0
	var stack: Array[Node] = [node]
	while stack.size() > 0:
		var cur: Node = stack.pop_back()
		if cur is GeometryInstance3D and cur is Node3D:
			var aabb: AABB = (cur as GeometryInstance3D).get_aabb()
			var xf: Transform3D = (cur as Node3D).global_transform
			for sx in [0.0, 1.0]:
				for sy in [0.0, 1.0]:
					for sz in [0.0, 1.0]:
						var corner := Vector3(
							aabb.position.x + aabb.size.x * sx,
							aabb.position.y + aabb.size.y * sy,
							aabb.position.z + aabb.size.z * sz
						)
						var wy: float = (xf * corner).y
						if not has_bounds or wy < min_y:
							min_y = wy
							has_bounds = true
		for child in cur.get_children():
			stack.append(child)
	return min_y if has_bounds else node.global_position.y

func _ground_node(target: Node3D, sink: float, margin: float, max_drop: float, apply_changes: bool) -> Dictionary:
	var before_y := target.global_position.y
	var bottom_y := _compute_world_bottom_y(target)
	var bottom_offset := before_y - bottom_y
	var ray_from := Vector3(target.global_position.x, bottom_y + margin, target.global_position.z)
	var ray_to := Vector3(target.global_position.x, bottom_y - max_drop, target.global_position.z)
	var space := target.get_world_3d().direct_space_state
	var query := PhysicsRayQueryParameters3D.create(ray_from, ray_to)
	var excludes: Array[RID] = []
	_collect_exclude_rids(target, excludes)
	query.exclude = excludes
	query.collide_with_bodies = true
	query.collide_with_areas = false
	var hit := space.intersect_ray(query)
	if hit.is_empty():
		return {"node": target.name, "ok": false, "error": "No ground collider hit", "before_y": snappedf(before_y, 0.001), "after_y": snappedf(before_y, 0.001), "delta_y": 0.0, "hit_surface": "", "applied": false}
	var hit_pos: Vector3 = hit["position"]
	var hit_normal: Vector3 = hit["normal"]
	var collider: Object = hit["collider"]
	var surface_name := str(collider.name) if collider is Node else str(collider)
	var after_y := hit_pos.y + bottom_offset - sink
	var delta_y := after_y - before_y
	if apply_changes and abs(delta_y) > 0.001:
		target.global_position.y = after_y
	return {
		"node": target.name,
		"ok": true,
		"before_y": snappedf(before_y, 0.001),
		"after_y": snappedf(after_y, 0.001),
		"delta_y": snappedf(delta_y, 0.001),
		"hit_y": snappedf(hit_pos.y, 0.001),
		"hit_surface": surface_name,
		"hit_normal_y": snappedf(hit_normal.y, 0.001),
		"mode": "apply" if apply_changes else "dry-run",
		"applied": apply_changes and abs(delta_y) > 0.001,
	}

func _make_box_body(body_name: String, pos: Vector3, size: Vector3, rot_deg: Vector3 = Vector3.ZERO) -> StaticBody3D:
	var body := StaticBody3D.new()
	body.name = body_name
	body.position = pos
	body.rotation_degrees = rot_deg
	var col := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = size
	col.shape = shape
	body.add_child(col)
	return body

func _make_rock(rock_name: String, pos: Vector3) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.name = rock_name
	var box := BoxMesh.new()
	box.size = Vector3(2.0, 2.0, 2.0)
	mi.mesh = box
	mi.position = pos
	return mi

func _run_self_test() -> int:
	var scene_root := Node3D.new()
	scene_root.name = "SelfTestRoot"
	root.add_child(scene_root)
	scene_root.add_child(_make_box_body("TestFlatTerrain", Vector3(0.0, -0.5, 0.0), Vector3(40.0, 1.0, 40.0)))
	scene_root.add_child(_make_box_body("TestOverheadRoof", Vector3(0.0, 12.0, 0.0), Vector3(8.0, 1.0, 8.0)))
	scene_root.add_child(_make_box_body("TestSlopeTerrain", Vector3(25.0, 1.5, 0.0), Vector3(12.0, 1.0, 12.0), Vector3(0.0, 0.0, 20.0)))
	var rock_float := _make_rock("RockFloating", Vector3(0.0, 6.0, 0.0))
	var rock_grounded := _make_rock("RockGrounded", Vector3(8.0, 1.0, 0.0))
	var rock_slope := _make_rock("RockSlope", Vector3(25.0, 8.0, 0.0))
	scene_root.add_child(rock_float)
	scene_root.add_child(rock_grounded)
	scene_root.add_child(rock_slope)
	await _wait_physics(3)
	var r1 := _ground_node(rock_float, 0.0, 0.25, 100.0, true)
	var r2 := _ground_node(rock_grounded, 0.0, 0.25, 100.0, true)
	var r3 := _ground_node(rock_slope, 0.0, 0.25, 100.0, true)
	r1["passed"] = r1["ok"] and r1["hit_surface"] == "TestFlatTerrain" and r1["after_y"] < r1["before_y"] and abs(r1["after_y"] - 1.0) < EPSILON
	r2["passed"] = r2["ok"] and r2["hit_surface"] == "TestFlatTerrain" and abs(r2["delta_y"]) < EPSILON
	r3["passed"] = r3["ok"] and r3["hit_surface"] == "TestSlopeTerrain" and r3["after_y"] < r3["before_y"] and r3["hit_normal_y"] < 0.99
	var all_passed := bool(r1["passed"]) and bool(r2["passed"]) and bool(r3["passed"])
	print("AUTO_GROUND_JSON:" + JSON.stringify({"tool": "auto_ground.gd", "mode": "self-test", "all_passed": all_passed, "tests": {"floating_rock": r1, "grounded_rock": r2, "slope_rock": r3}}))
	return 0 if all_passed else 1

func _run() -> void:
	var cfg := _parse_args()
	if cfg["self_test"]:
		quit(await _run_self_test())
		return
	var scene_path: String = cfg["scene"]
	var node_name: String = cfg["node"]
	if scene_path.is_empty() or node_name.is_empty():
		print("AUTO_GROUND_JSON:" + JSON.stringify({"ok": false, "error": "Missing --scene or --node"}))
		quit(2); return
	var packed := ResourceLoader.load(scene_path)
	if packed == null or not (packed is PackedScene):
		print("AUTO_GROUND_JSON:" + JSON.stringify({"ok": false, "error": "Failed to load: " + scene_path}))
		quit(3); return
	var inst := (packed as PackedScene).instantiate()
	root.add_child(inst)
	await _wait_physics(int(cfg["wait_frames"]))
	var target := inst.find_child(node_name, true, false)
	if target == null or not (target is Node3D):
		print("AUTO_GROUND_JSON:" + JSON.stringify({"ok": false, "error": "Node3D not found: " + node_name}))
		quit(4); return
	var result := _ground_node(target as Node3D, float(cfg["sink"]), float(cfg["margin"]), float(cfg["max_drop"]), bool(cfg["apply"]))
	if bool(cfg["apply"]) and bool(result.get("applied", false)):
		var out_packed := PackedScene.new()
		if out_packed.pack(inst) == OK:
			result["saved"] = (ResourceSaver.save(out_packed, scene_path) == OK)
	print("AUTO_GROUND_JSON:" + JSON.stringify(result))
	quit(0 if bool(result.get("ok", false)) else 1)
