import bpy, json, os, math
from mathutils import Quaternion

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RIG_DIR = os.path.join(ROOT, "production/rig-tests/soviet-pechkin")
blend_path = os.path.join(RIG_DIR, "character_rig.blend")
if not os.path.isfile(blend_path):
    raise FileNotFoundError(blend_path)

bpy.ops.wm.open_mainfile(filepath=blend_path)
scene = bpy.context.scene
arm = bpy.data.objects.get("soviet_pechkin_Rig")
if arm is None or arm.type != "ARMATURE":
    raise RuntimeError("Expected Soviet Pechkin armature was not found")

# Dedicated artificial pose test. Original prepared PNG remains untouched.
# This is a pose adjustment on the existing flat puppet, not a redraw of hidden anatomy.
pose = {
    "upper_arm.L": (0.00, -0.22, 0.00),
    "forearm.L":   (0.00, -0.28, 0.00),
    "hand.L":      (0.00, -0.08, 0.00),
    "upper_arm.R": (0.00,  0.22, 0.00),
    "forearm.R":   (0.00,  0.28, 0.00),
    "hand.R":      (0.00,  0.08, 0.00),
    "thigh.L":     (0.00,  0.10, 0.00),
    "shin.L":      (0.00, -0.08, 0.00),
    "thigh.R":     (0.00, -0.10, 0.00),
    "shin.R":      (0.00,  0.08, 0.00),
}
scene.frame_set(12)
for name, angles in pose.items():
    pb = arm.pose.bones.get(name)
    if pb is None:
        raise RuntimeError("Missing pose bone: " + name)
    pb.rotation_mode = "XYZ"
    pb.rotation_euler = angles
    pb.keyframe_insert(data_path="rotation_euler", frame=12, group="Pechkin_Artificial_Pose")

scene.frame_start, scene.frame_end = 1, 24
scene.frame_set(12)
scene.render.filepath = os.path.join(RIG_DIR, "preview.png")
bpy.ops.render.render(write_still=True)

report_path = os.path.join(RIG_DIR, "validation.json")
with open(report_path, encoding="utf-8") as f:
    report = json.load(f)
report["pose_revision"] = {
    "name": "Pechkin_Artificial_Standing_Test",
    "frame": 12,
    "adjusted_bones": list(pose.keys()),
    "source_artwork_unchanged": True,
    "note": "Artificial armature pose test on the existing single-plane artwork. Not a clean cutout turnaround; inspect deformation before production use."
}
report["status"] = "artificial_pose_test_rendered; visual_deformation_review_required"
with open(report_path, "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)

bpy.ops.wm.save_as_mainfile(filepath=blend_path)
print("PECHKIN_POSE_TEST_OK", json.dumps(report["pose_revision"], ensure_ascii=False))
