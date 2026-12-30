#!/usr/bin/env python3
"""Render a looping, armature-driven transparent acting pass from an existing Blender cut-out rig."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy

FPS = 24
FRAME_END = 96


def key_bone(armature, name, frames):
    bone = armature.pose.bones.get(name)
    if bone is None:
        return False
    bone.rotation_mode = "XYZ"
    for frame, angle in frames:
        bone.rotation_euler[2] = angle
        bone.keyframe_insert(data_path="rotation_euler", frame=frame, group=name)
    return True


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(args) != 2:
        raise SystemExit("Usage: render_rigged_character.py -- <actor_id> <output_dir>")
    actor_id, output_dir = args
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    armatures = [obj for obj in bpy.data.objects if obj.type == "ARMATURE"]
    if not armatures:
        raise RuntimeError(f"{actor_id}: the .blend file contains no armature")
    armature = armatures[0]
    scene = bpy.context.scene
    if scene.camera is None:
        raise RuntimeError(f"{actor_id}: rig has no camera")
    if not armature.pose.bones.get("head"):
        raise RuntimeError(f"{actor_id}: rig has no head control bone")

    width = int(scene.render.resolution_x or 768)
    height = int(scene.render.resolution_y or 768)
    scale = min(1.0, 768.0 / max(width, height))
    scene.render.resolution_x = max(1, round(width * scale))
    scene.render.resolution_y = max(1, round(height * scale))
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 18
    scene.render.film_transparent = True
    scene.render.use_file_extension = True
    scene.frame_start = 1
    scene.frame_end = FRAME_END
    scene.camera.data.dof.use_dof = False

    # Preserve the approved character artwork and face atlases. Animate the existing
    # skeletal controls with a restrained idle, head response, gesture and optional tail.
    sway = [(1, 0.0), (25, 0.018), (49, 0.0), (73, -0.018), (97, 0.0)]
    head = [(1, 0.0), (25, -0.025), (49, 0.0), (73, 0.022), (97, 0.0)]
    gesture = [(1, 0.0), (19, 0.0), (29, -0.10), (41, -0.16), (53, -0.08), (65, 0.02), (79, 0.0), (97, 0.0)]
    counter = [(1, 0.0), (19, 0.0), (29, 0.055), (41, 0.08), (53, 0.04), (65, -0.01), (79, 0.0), (97, 0.0)]

    torso_name = "torso" if armature.pose.bones.get("torso") else "spine"
    key_bone(armature, torso_name, sway)
    key_bone(armature, "head", head)
    wave_name = "upper_arm.R" if armature.pose.bones.get("upper_arm.R") else "upper_arm.L"
    key_bone(armature, wave_name, gesture)
    forearm_name = "forearm.R" if armature.pose.bones.get("forearm.R") else "forearm.L"
    key_bone(armature, forearm_name, counter)
    key_bone(armature, "tail.base", [(1, 0.0), (25, 0.05), (49, 0.0), (73, -0.05), (97, 0.0)])
    key_bone(armature, "tail.tip", [(1, 0.0), (25, -0.08), (49, 0.0), (73, 0.08), (97, 0.0)])

    # Facial atlases are driven by the head bone's emotion_preset property.
    # Each change lands on adjacent integer frames, so the discrete driver never
    # evaluates an in-between preset during the 24-fps render.
    head_bone = armature.pose.bones["head"]
    if "emotion_preset" in head_bone:
        for frame, preset in [
            (1, 0), (22, 0),
            (23, 2), (43, 2),
            (44, 1), (66, 1),
            (67, 3), (88, 3),
            (89, 0), (97, 0)
        ]:
            head_bone["emotion_preset"] = preset
            head_bone.keyframe_insert(data_path='["emotion_preset"]', frame=frame, group="FaceControls")

    # Auto-clamped Bezier curves keep the 4-second loop smooth at its seam.
    # (On Blender versions exposing legacy fcurves; key controls remain valid without it.)
    if armature.animation_data and armature.animation_data.action:
        curves = getattr(armature.animation_data.action, "fcurves", None)
        if curves is not None:
            for curve in curves:
                for point in curve.keyframe_points:
                    point.interpolation = "BEZIER"
                    point.handle_left_type = "AUTO_CLAMPED"
                    point.handle_right_type = "AUTO_CLAMPED"

    for frame in range(1, FRAME_END + 1):
        scene.frame_set(frame)
        scene.render.filepath = str(output / f"frame_{frame:04d}.png")
        bpy.ops.render.render(write_still=True)

    report = {
        "actor": actor_id,
        "rig": armature.name,
        "fps": FPS,
        "frames": FRAME_END,
        "loop_seconds": FRAME_END / FPS,
        "render_size": [scene.render.resolution_x, scene.render.resolution_y],
        "alpha": "RGBA straight; transparent film background",
        "animated_controls": [name for name in (
            torso_name, "head", wave_name, forearm_name, "tail.base", "tail.tip"
        ) if armature.pose.bones.get(name)],
        "face_atlas": "original rig atlas with discrete neutral, surprise, joy and sad acting beats",
        "status": "rendered"
    }
    (output / "acting-pass.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("RIGGED_ACTOR_PASS", json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
