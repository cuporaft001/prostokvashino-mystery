#!/usr/bin/env python3
"""Build a true 2D cut-out rig from manually prepared transparent PNG parts.

Run:
  blender --background --factory-startup --python scripts/build_cutout_rig.py -- fyodor
Each actor needs production/assets/characters/rigging/<actor>/rig.json and parts/*.png.
Bone head/tail coordinates are normalized [0..1], origin top-left. Sprite
pivot_px uses PNG pixel coordinates, also origin top-left.
"""
import bpy
import json
import math
import sys
from pathlib import Path
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
RIG_ROOT = ROOT / "production/assets/characters/rigging"
OUT_ROOT = ROOT / "production/actor-rigs"

def fail(message):
    raise SystemExit("CUTOUT_RIG_ERROR: " + message)

def load_config(actor):
    path = RIG_ROOT / actor / "rig.json"
    if not path.is_file():
        fail(f"Missing {path}. Copy the actor template and fill its landmarks/parts.")
    cfg = json.loads(path.read_text(encoding="utf-8"))
    # Generated crop geometry belongs in manifest.json, not rig.json.
    manifest_path = RIG_ROOT / actor / "parts" / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        derived = {item["name"]: item for item in manifest.get("parts", [])}
        for part in cfg.get("parts", []):
            item = derived.get(part.get("name"))
            if item:
                part["pivot_px"] = item["pivot_px"]
                part["canvas_pivot_px"] = item["canvas_pivot_px"]
                part["bbox_px"] = item["bbox_px"]
                part["depth"] = item.get("depth", part.get("depth", 0.0))
    if cfg.get("actor") != actor:
        fail(f"Config actor mismatch in {path}")
    canvas = cfg.get("canvas_px", {})
    w, h = canvas.get("width"), canvas.get("height")
    if not isinstance(w, int) or not isinstance(h, int) or min(w, h) <= 0:
        fail("canvas_px.width/height must be positive integers")
    bones, parts = cfg.get("bones", []), cfg.get("parts", [])
    if not bones or not parts:
        fail("No bones/parts configured. A template is not a completed cut-out rig.")
    names = {b.get("name") for b in bones}
    if len(names) != len(bones) or None in names:
        fail("Bone names must be unique and non-empty")
    for b in bones:
        for key in ("head", "tail"):
            p = b.get(key)
            if not isinstance(p, list) or len(p) != 2 or not all(isinstance(v, (int,float)) for v in p):
                fail(f"Bone {b.get('name')} needs numeric {key} [x,y] normalized coordinates")
            if not all(0 <= v <= 1 for v in p):
                fail(f"Bone {b.get('name')} {key} must be within [0,1]")
        if b.get("parent") and b["parent"] not in names:
            fail(f"Unknown parent bone {b['parent']}")
    for p in parts:
        if p.get("bone") not in names:
            fail(f"Part {p.get('name')} references unknown bone {p.get('bone')}")
        image = RIG_ROOT / actor / "parts" / p.get("file", "")
        if not image.is_file() or image.suffix.lower() != ".png":
            fail(f"Missing transparent PNG layer: {image}")
        pivot = p.get("pivot_px")
        if not isinstance(pivot, list) or len(pivot) != 2 or not all(isinstance(v,(int,float)) for v in pivot):
            fail(f"Part {p.get('name')} needs pivot_px [x,y] in its PNG")
    return cfg, w, h

def px_to_blender(px_x, px_y, width, height, scale):
    """Map source-image top-left pixel coordinates to Blender world XYZ."""
    return ((px_x - width / 2) * scale, 0.0, (height / 2 - px_y) * scale)

def world_xy(px, py, width, height, scale):
    x, _, z = px_to_blender(px, py, width, height, scale)
    return (x, z)

def world_xyz(px, py, width, height, scale):
    return px_to_blender(px, py, width, height, scale)

def make_armature(actor, cfg, width, height, scale):
    data = bpy.data.armatures.new(actor + "_CutoutArmature")
    arm = bpy.data.objects.new(actor + "_CUTOUT_RIG", data)
    bpy.context.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    edit = {}
    for spec in cfg["bones"]:
        bone = data.edit_bones.new(spec["name"])
        bone.head = world_xyz(spec["head"][0]*width, spec["head"][1]*height, width, height, scale)
        bone.tail = world_xyz(spec["tail"][0]*width, spec["tail"][1]*height, width, height, scale)
        if (bone.tail - bone.head).length < 0.0001:
            fail("Zero-length bone: " + spec["name"])
        # All cutout sprites lie in the source image XZ plane. Align local Z
        # with the plane normal (world Y), so pose rotation around local Z
        # bends the limb in 2D instead of twisting it along the bone's length.
        bone.align_roll(Vector((0.0, 1.0, 0.0)))
        edit[spec["name"]] = bone
    for spec in cfg["bones"]:
        if spec.get("parent"):
            edit[spec["name"]].parent = edit[spec["parent"]]
            edit[spec["name"]].use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.show_in_front = True
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
    return arm

def sprite_material(name, image):
    """Unlit emission sprite with alpha preserved for pixel-faithful 2D renders."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    emission = nodes.new("ShaderNodeEmission")
    tex = nodes.new("ShaderNodeTexImage")
    transparent = nodes.new("ShaderNodeBsdfTransparent")
    mix = nodes.new("ShaderNodeMixShader")
    tex.image = image
    tex.interpolation = "Closest"
    mat.node_tree.links.new(tex.outputs["Color"], emission.inputs["Color"])
    mat.node_tree.links.new(tex.outputs["Alpha"], mix.inputs[0])
    mat.node_tree.links.new(transparent.outputs["BSDF"], mix.inputs[1])
    mat.node_tree.links.new(emission.outputs["Emission"], mix.inputs[2])
    mat.node_tree.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"
    elif hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    return mat

def make_sprite(actor, part, arm, width, height, scale):
    path = RIG_ROOT / actor / "parts" / part["file"]
    if part["name"] == "torso":
        repaired = RIG_ROOT / actor / "parts" / "torso-inpainted.png"
        if repaired.is_file():
            path = repaired
    if part["name"] == "head":
        repaired = RIG_ROOT / actor / "parts" / "head_base.png"
        if repaired.is_file():
            path = repaired
    image = bpy.data.images.load(str(path), check_existing=False)
    image.alpha_mode = "STRAIGHT"
    image.pack()
    iw, ih = [int(v) for v in image.size]
    bbox = part.get("bbox_px")
    if not isinstance(bbox, list) or len(bbox) != 4:
        fail(f"Part {part['name']} needs bbox_px [x0,y0,x1,y1] from parts/manifest.json")
    x0, y0, x1, y1 = [int(v) for v in bbox]
    if x1 - x0 != iw or y1 - y0 != ih:
        fail(f"Part {part['name']} crop size {iw}x{ih} does not match manifest bbox {bbox}")
    # Mesh vertices stay in original source-canvas coordinates.
    verts = [
        px_to_blender(x0, y0, width, height, scale),
        px_to_blender(x1, y0, width, height, scale),
        px_to_blender(x1, y1, width, height, scale),
        px_to_blender(x0, y1, width, height, scale),
    ]
    mesh = bpy.data.meshes.new(actor + "_" + part["name"] + "_Mesh")
    mesh.from_pydata(verts, [], [(0,1,2,3)])
    mesh.update()
    uv = mesh.uv_layers.new(name="SpriteUV")
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            vi = mesh.loops[li].vertex_index
            # Blender image UV origin is bottom-left; source PNG origin is top-left.
            uv.data[li].uv = [(0,1),(1,1),(1,0),(0,0)][vi]
    obj = bpy.data.objects.new(actor + "_" + part["name"], mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(sprite_material(obj.name + "_Material", image))
    obj.location = (0.0, float(part.get("depth", 0.0)), 0.0)
    obj.rotation_euler = (0.0, 0.0, 0.0)
    group = obj.vertex_groups.new(name=part["bone"])
    group.add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
    modifier = obj.modifiers.new(name=actor + "_" + part["name"] + "_Armature", type="ARMATURE")
    modifier.object = arm
    modifier.use_vertex_groups = True
    modifier.use_bone_envelopes = False
    obj["rig_part"] = part["name"]
    obj["attached_bone"] = part["bone"]
    obj["source_png"] = str(path.relative_to(ROOT))
    obj["source_canvas_bbox_px"] = bbox
    obj["binding"] = "armature_modifier_vertex_group"
    return obj

def initialize_face_controls(actor, arm):
    """Expose one consistent facial-control API on every character head bone."""
    head = arm.pose.bones.get("head")
    if head is None:
        fail(f"{actor}: facial controls require a head bone")
    # Manual indices are used when emotion_preset is -1.
    controls = {
        "eye_index": (0, 0, 3),
        "brow_index": (0, 0, 3),
        "mouth_index": (0, 0, 4),
        "emotion_preset": (0, -1, 3),
    }
    for name, (default, minimum, maximum) in controls.items():
        head[name] = default
        try:
            head.id_properties_ui(name).update(
                default=default, min=minimum, max=maximum,
                description=f"{actor} facial control: {name}"
            )
        except (AttributeError, TypeError):
            pass
    head["face_preset_map"] = "0=neutral, 1=joy, 2=surprise, 3=sad; -1=manual indices"
    head["face_control_help"] = "Set emotion_preset=-1 to use eye_index, brow_index and mouth_index independently."
    return head


def add_face_variant_layers(actor, cfg, arm, width, height, scale):
    face_dir = RIG_ROOT / actor / "parts" / "face_variants"
    if not face_dir.is_dir():
        return []
    head = arm.pose.bones.get("head")
    if head is None:
        fail(f"{actor}: face variants require a head bone")
    initialize_face_controls(actor, arm)
    manifest_path = RIG_ROOT / actor / "parts" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    meta = next((p for p in manifest.get("parts", []) if p["name"] == "head"), None)
    if not meta:
        fail(f"{actor}: missing head crop metadata")
    bbox = meta["bbox_px"]
    created = []
    variant_order = {
        "eyes": ("open", "blink", "laugh", "sad"),
        "brows": ("neutral", "joy", "surprise", "sad"),
        "mouth": ("closed", "open_a", "open_o", "smile", "sad"),
    }
    group_controls = {
        "eyes": "eye_index",
        "brows": "brow_index",
        "mouth": "mouth_index",
    }
    preset_names = ("neutral", "joy", "surprise", "sad")
    for group_name, prop_name in group_controls.items():
        folder = face_dir / group_name
        if not folder.is_dir():
            # Legacy pilot Sharik predates the independent brow atlas. New package
            # builds enforce all three groups in build_rig_batch.py.
            if group_name == "brows":
                continue
            fail(f"{actor}: missing {group_name} face-variant directory")
        files_by_name = {path.stem: path for path in folder.glob("*.png")}
        ordered_names = [name for name in variant_order[group_name] if name in files_by_name]
        minimum = 3 if group_name == "eyes" else (4 if group_name == "mouth" else 4)
        if len(ordered_names) < minimum:
            fail(f"{actor}: incomplete {group_name} variants; found {ordered_names}")
        preset_targets = {
            "eyes": (0, 2, 0, ordered_names.index("sad") if "sad" in ordered_names else 1),
            "brows": (0, 1, 2, 3),
            "mouth": (0, 3, 2, ordered_names.index("sad") if "sad" in ordered_names else 2),
        }[group_name]
        for index, variant_name in enumerate(ordered_names):
            image_path = files_by_name[variant_name]
            part = {
                "name": f"face_{group_name}_{variant_name}",
                "file": str(image_path.relative_to(RIG_ROOT / actor / "parts")),
                "bone": "head",
                "pivot_px": meta["pivot_px"],
                "bbox_px": bbox,
                "depth": -0.071,
            }
            obj = make_sprite(actor, part, arm, width, height, scale)
            obj.name = actor + "_" + part["name"]
            conditions = [
                f"(emotion_preset == {preset} and {index} != {preset_targets[preset]})"
                for preset in range(4)
            ]
            conditions.append(f"(emotion_preset < 0 and {prop_name} != {index})")
            expression = "(" + " or ".join(conditions) + ")"
            # Drive render and viewport visibility from the same head-bone properties;
            # otherwise all alternative face textures would stack in the Blender viewport.
            for visibility_prop in ("hide_render", "hide_viewport"):
                driver = obj.driver_add(visibility_prop).driver
                driver.type = "SCRIPTED"
                for variable_name in (prop_name, "emotion_preset"):
                    variable = driver.variables.new()
                    variable.name = variable_name
                    variable.type = "SINGLE_PROP"
                    variable.targets[0].id = arm
                    variable.targets[0].data_path = f'pose.bones["head"]["{variable_name}"]'
                driver.expression = expression
            created.append(obj.name)
    return created

def build(actor):
    cfg, width, height = load_config(actor)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    scale = 2.0 / height
    arm = make_armature(actor, cfg, width, height, scale)
    for p in cfg["parts"]:
        if p["name"] in ("head", "torso"):
            x0, y0, x1, y1 = p["bbox_px"]
            corners = [px_to_blender(x0,y0,width,height,scale),
                       px_to_blender(x1,y0,width,height,scale),
                       px_to_blender(x1,y1,width,height,scale),
                       px_to_blender(x0,y1,width,height,scale)]
            print("CUTOUT_CANVAS_COORDS", p["name"], "bbox_xyxy", p["bbox_px"], "world_corners", corners)
    sprites = [make_sprite(actor, p, arm, width, height, scale) for p in cfg["parts"]]
    initialize_face_controls(actor, arm)
    face_layers = add_face_variant_layers(actor, cfg, arm, width, height, scale)
    # Sprites stay in source-canvas coordinates and deform through Armature Modifiers.
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {
        e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items
    } else "BLENDER_EEVEE"
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = False
    if scene.world is None:
        scene.world = bpy.data.worlds.new(actor + "_TestWorld")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get("Background")
    if background:
        background.inputs["Color"].default_value = (0.5, 0.5, 0.5, 1.0)
        background.inputs["Strength"].default_value = 1.0
    bpy.ops.object.camera_add(location=(0,-8,0))
    camera = bpy.context.object
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 2.0
    camera.rotation_euler = (math.radians(90),0,0)
    scene.camera = camera
    out = OUT_ROOT / actor
    out.mkdir(parents=True, exist_ok=True)
    blend = out / (actor + "_cutout_rig.blend")
    # Deterministic unlit render setup and two diagnostic poses.
    # The 2D rig's local Z axis is aligned to the image-plane normal above.
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.render.image_settings.color_mode = "RGBA"
    scene.camera.data.lens = 50
    preview_dir = RIG_ROOT / "previews"
    preview_dir.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str((preview_dir / f"{actor}-neutral.png"))
    bpy.context.view_layer.update()
    bpy.ops.render.render(write_still=True)

    pose_angles = {
        "upper_arm.L": -0.45, "forearm.L": -0.65,
        "upper_arm.R": 0.45, "forearm.R": 0.65,
        "head": -0.12, "tail.base": -0.35, "tail.tip": -0.55,
        "thigh.L": -0.10, "shin.L": 0.15,
        "thigh.R": 0.10, "shin.R": -0.15
    }
    for bone_name, angle in pose_angles.items():
        if bone_name in arm.pose.bones:
            arm.pose.bones[bone_name].rotation_mode = "XYZ"
            arm.pose.bones[bone_name].rotation_euler[2] = angle
    bpy.context.view_layer.update()
    scene.render.filepath = str((RIG_ROOT / "previews" / f"{actor}-control-pose.png"))
    bpy.ops.render.render(write_still=True)
    # Save the rig in its neutral pose, not the diagnostic pose.
    for pose_bone in arm.pose.bones:
        pose_bone.rotation_euler = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    report = {
        "actor": actor,
        "rig_type": "2D cut-out sprites with Armature Modifier + full-weight vertex groups",
        "source_config": str((RIG_ROOT / actor / "rig.json").relative_to(ROOT)),
        "canvas_px": [width, height],
        "bone_count": len(cfg["bones"]),
        "parts": [{"name": p["name"], "bone": p["bone"], "file": p["file"]} for p in cfg["parts"]],
        "face_variant_layers": face_layers,
        "face_controls": ({"emotion_preset": {"0": "neutral", "1": "joy", "2": "surprise", "3": "sad", "-1": "manual"}, "eye_index": {"0": "open", "1": "blink", "2": "laugh", "3": "sad"}, "brow_index": {"0": "neutral", "1": "joy", "2": "surprise", "3": "sad"}, "mouth_index": {"0": "closed", "1": "open_a", "2": "open_o", "3": "smile", "4": "sad"}, "default_emotion_preset": 0} if face_layers else None),
        "test_background_rgb": [0.5, 0.5, 0.5],
        "blend_file": str(blend.relative_to(ROOT)),
        "status": "built; neutral canvas placement preserved; requires visual motion review"
    }
    (out / "cutout-validation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("CUTOUT_RIG_BUILT", json.dumps(report,ensure_ascii=False))
    return report

def main():
    actors = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    if not actors:
        actors = ["fyodor","matroskin","sharik","pechkin","fyodor_modern","matroskin_modern","sharik_modern","pechkin_modern"]
    reports = [build(actor) for actor in actors]
    print("CUTOUT_RIG_BATCH_COMPLETE", len(reports))

if __name__ == "__main__":
    main()
