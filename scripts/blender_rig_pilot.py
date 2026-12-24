import bpy
import json
import math
import os
from mathutils import Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
IMAGE_PATH = os.path.join(ROOT, "production/assets/characters/prepared/soviet/fyodor.png")
OUT_DIR = os.path.join(ROOT, "production/rig-tests/soviet-fyodor")
os.makedirs(OUT_DIR, exist_ok=True)

if not os.path.isfile(IMAGE_PATH):
    raise FileNotFoundError("Prepared source image missing: " + IMAGE_PATH)

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
for datablocks in (bpy.data.meshes, bpy.data.curves, bpy.data.armatures, bpy.data.materials, bpy.data.images, bpy.data.actions):
    pass

img = bpy.data.images.load(IMAGE_PATH, check_existing=True)
img.pack()
w, h = img.size
aspect = w / h
plane_w = 2.0 * aspect
plane_h = 2.0

# Dense, UV-mapped puppet mesh. The source artwork remains unchanged as a texture.
nx, nz = 24, 48
verts, faces = [], []
for iz in range(nz + 1):
    z = -plane_h / 2 + plane_h * iz / nz
    for ix in range(nx + 1):
        x = -plane_w / 2 + plane_w * ix / nx
        verts.append((x, 0.0, z))
for iz in range(nz):
    for ix in range(nx):
        a = iz * (nx + 1) + ix
        faces.append((a, a + 1, a + nx + 2, a + nx + 1))
mesh = bpy.data.meshes.new("Fyodor_Puppet_Mesh")
mesh.from_pydata(verts, [], faces)
mesh.update()
uv = mesh.uv_layers.new(name="UVMap")
for poly in mesh.polygons:
    for li in poly.loop_indices:
        vi = mesh.loops[li].vertex_index
        ix = vi % (nx + 1)
        iz = vi // (nx + 1)
        uv.data[li].uv = (ix / nx, iz / nz)

mat = bpy.data.materials.new("Fyodor_Original_Artwork")
mat.use_nodes = True
nodes = mat.node_tree.nodes
links = mat.node_tree.links
bsdf = nodes.get("Principled BSDF")
tex = nodes.new("ShaderNodeTexImage")
tex.image = img
links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
if hasattr(mat, "surface_render_method"):\n    mat.surface_render_method = "DITHERED"\nelif hasattr(mat, "blend_method"):\n    mat.blend_method = "BLEND"
mesh.materials.append(mat)
puppet = bpy.data.objects.new("Fyodor_Original_Artwork_Puppet", mesh)
bpy.context.collection.objects.link(puppet)

# Normalized 2D skeleton positions: (x, z), with image center at (0,0).
# This is a first-pass layout for the front-view Soviet Fyodor reference.
def p(x, z):
    return ((x - 0.5) * plane_w, 0.0, (z - 0.5) * plane_h)

bone_defs = [
    ("root", (0.50, 0.40), (0.50, 0.48), None),
    ("pelvis", (0.50, 0.40), (0.50, 0.48), "root"),
    ("spine", (0.50, 0.45), (0.50, 0.66), "pelvis"),
    ("neck", (0.50, 0.66), (0.50, 0.77), "spine"),
    ("head", (0.50, 0.73), (0.50, 0.98), "neck"),
    ("upper_arm.L", (0.39, 0.65), (0.27, 0.54), "spine"),
    ("forearm.L", (0.27, 0.54), (0.20, 0.43), "upper_arm.L"),
    ("hand.L", (0.20, 0.43), (0.19, 0.39), "forearm.L"),
    ("upper_arm.R", (0.61, 0.65), (0.73, 0.54), "spine"),
    ("forearm.R", (0.73, 0.54), (0.80, 0.43), "upper_arm.R"),
    ("hand.R", (0.80, 0.43), (0.81, 0.39), "forearm.R"),
    ("thigh.L", (0.46, 0.42), (0.43, 0.23), "pelvis"),
    ("shin.L", (0.43, 0.23), (0.42, 0.04), "thigh.L"),
    ("foot.L", (0.42, 0.04), (0.34, 0.02), "shin.L"),
    ("thigh.R", (0.54, 0.42), (0.57, 0.23), "pelvis"),
    ("shin.R", (0.57, 0.23), (0.58, 0.04), "thigh.R"),
    ("foot.R", (0.58, 0.04), (0.66, 0.02), "shin.R"),
]

arm_data = bpy.data.armatures.new("Fyodor_Rig")
arm = bpy.data.objects.new("Fyodor_Rig", arm_data)
bpy.context.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
edit_bones = {}
for name, head, tail, parent in bone_defs:
    b = arm_data.edit_bones.new(name)
    b.head = p(*head)
    b.tail = p(*tail)
    edit_bones[name] = b
for name, head, tail, parent in bone_defs:
    if parent:
        edit_bones[name].parent = edit_bones[parent]
        edit_bones[name].use_connect = False
bpy.ops.object.mode_set(mode="OBJECT")

# Smooth distance-based weights over the image mesh; this produces a functional
# first-pass puppet, not hand-painted production weights.
segments = {}
for name, head, tail, _ in bone_defs:
    segments[name] = (Vector(p(*head)), Vector(p(*tail)))
groups = {name: puppet.vertex_groups.new(name=name) for name, *_ in bone_defs}
for v in mesh.vertices:
    point = Vector(v.co)
    scores = []
    for name, (a, b) in segments.items():
        ab = b - a
        t = max(0.0, min(1.0, (point - a).dot(ab) / max(ab.length_squared, 1e-8)))
        closest = a + t * ab
        d = (point - closest).length
        scores.append((name, 1.0 / ((d + 0.035) ** 2)))
    total = sum(s for _, s in scores)
    for name, score in scores:
        weight = score / total
        if weight > 0.015:
            groups[name].add([v.index], weight, "REPLACE")

mod = puppet.modifiers.new("Fyodor_Armature_Deform", "ARMATURE")
mod.object = arm
puppet.parent = arm

# Simple test action: arm raise / return. This is for validation of deformation.
bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode="POSE")
for pb in arm.pose.bones:
    pb.rotation_mode = "XYZ"
bpy.context.scene.frame_start = 1
bpy.context.scene.frame_end = 24
for frame, angle in ((1, 0.0), (12, math.radians(-18)), (24, 0.0)):
    arm.pose.bones["upper_arm.L"].rotation_euler[1] = angle
    arm.pose.bones["forearm.L"].rotation_euler[1] = math.radians(-12) if frame == 12 else 0.0
    arm.pose.bones["upper_arm.L"].keyframe_insert(data_path="rotation_euler", frame=frame)
    arm.pose.bones["forearm.L"].keyframe_insert(data_path="rotation_euler", frame=frame)
bpy.ops.object.mode_set(mode="OBJECT")

# Camera and lighting for a transparent preview render.
scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items} else "BLENDER_EEVEE"
scene.render.resolution_x = 640
scene.render.resolution_y = 640
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = True
scene.world.color = (0.05, 0.05, 0.05)
bpy.ops.object.camera_add(location=(0, -8, 0))
camera = bpy.context.object
camera.name = "Rig_Test_Camera"
camera.data.type = "ORTHO"
camera.data.ortho_scale = 2.5
camera.rotation_euler = (math.radians(90), 0, 0)
scene.camera = camera
bpy.ops.object.light_add(type="AREA", location=(0, -4, 3))
light = bpy.context.object
light.data.energy = 500
light.data.shape = "DISK"
light.data.size = 5
light.rotation_euler = (math.radians(25), 0, 0)
scene.frame_set(1)
scene.render.filepath = os.path.join(OUT_DIR, "preview.png")
bpy.ops.render.render(write_still=True)

# Validate structural rig properties and write a machine-readable report.
report = {
    "source": os.path.relpath(IMAGE_PATH, ROOT),
    "source_dimensions": [int(w), int(h)],
    "mesh_vertices": len(mesh.vertices),
    "mesh_faces": len(mesh.polygons),
    "bones": [b.name for b in arm.data.bones],
    "vertex_groups": [g.name for g in puppet.vertex_groups],
    "armature_modifier": mod.object.name if mod.object else None,
    "test_action": arm.animation_data.action.name if arm.animation_data and arm.animation_data.action else None,
    "frames": [1, 12, 24],
    "status": "prototype_generated; visual deformation review required"
}
with open(os.path.join(OUT_DIR, "validation.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT_DIR, "fyodor_rig.blend"))
print("BLENDER_RIG_PILOT_OK", json.dumps(report, ensure_ascii=False))
