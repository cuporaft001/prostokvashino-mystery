#!/usr/bin/env python3
"""Render scene-directed cut-out performances and Rhubarb-driven mouth cues in Blender."""
from __future__ import annotations

import json
import math
import struct
import sys
import time
from pathlib import Path

import bpy

FPS = 24
DEFAULT_FRAMES = 96

EMOTION_VALUES = {
    "neutral": 0, "joy": 1, "surprise": 2, "sad": 3,
    "annoyed": 4, "fear": 5, "curious": 6, "laugh": 7,
    "concerned": 8, "speaking": 9,
}
PACKAGE23_FACE = {
    "neutral": (0, 0, 1), "joy": (0, 1, 2), "surprise": (7, 1, 3),
    "sad": (5, 3, 5), "annoyed": (8, 2, 5), "fear": (7, 4, 6),
    "curious": (2, 1, 2), "laugh": (6, 1, 7), "concerned": (9, 4, 5),
}
LEGACY_FACE = {
    "neutral": (0, 0, 0), "joy": (0, 1, 3), "surprise": (0, 2, 1),
    "sad": (3, 3, 4), "annoyed": (0, 3, 4), "fear": (0, 2, 1),
    "curious": (0, 1, 0), "laugh": (2, 1, 3), "concerned": (3, 3, 4),
}
PACKAGE23_VISEMES = {"A": 4, "B": 4, "C": 6, "D": 4, "E": 4, "F": 6, "G": 3, "H": 4, "X": 1}
LEGACY_VISEMES = {"A": 1, "B": 1, "C": 2, "D": 1, "E": 1, "F": 2, "G": 1, "H": 1, "X": 0}


def bone_name(armature, candidates):
    for name in candidates:
        if armature.pose.bones.get(name):
            return name
    return None


def put_property(bone, name, value, frame, group="FaceControls", interpolation="CONSTANT"):
    if bone is None or name not in bone:
        return False
    bone[name] = value
    bone.keyframe_insert(data_path=f'["{name}"]', frame=frame, group=group)
    try:
        owner = getattr(bone, "id_data", None)
        animation_data = getattr(owner, "animation_data", None)
        action = getattr(animation_data, "action", None)
        curves = getattr(action, "fcurves", None)
        if curves is not None:
            expected_path = f'pose.bones["{bone.name}"]["{name}"]'
            for curve in curves:
                if curve.data_path == expected_path:
                    for point in curve.keyframe_points:
                        if abs(point.co.x - frame) < 0.01:
                            point.interpolation = interpolation
    except (AttributeError, TypeError, RuntimeError):
        # Key insertion is still valid on Blender builds where the legacy Action.fcurves API is absent.
        pass
    return True

def put_bone_pose(armature, name, frames):
    bone = armature.pose.bones.get(name) if name else None
    if bone is None:
        return False
    bone.rotation_mode = "XYZ"
    for frame, angle in frames:
        bone.rotation_euler[2] = angle
        bone.keyframe_insert(data_path="rotation_euler", frame=frame, group=name)
    return True


def frame_at(fraction, frame_count):
    return max(1, min(frame_count, int(round(1 + fraction * (frame_count - 1)))))


def curve_frames(points, frame_count):
    """Convert normalized 0..1 keyframe positions into unique frame indices."""
    result = {}
    for fraction, value in points:
        result[frame_at(fraction, frame_count)] = value
    return sorted(result.items())


def action_curves(action, frame_count, actor_id):
    """Distinct gesture profiles, normalized to the spoken line or scene duration."""
    neutral = [(0.0, 0.0), (0.28, 0.018), (0.52, 0.0), (0.78, -0.018), (1.0, 0.0)]
    head_listen = [(0.0, 0.0), (0.24, -0.045), (0.38, 0.0), (0.70, 0.025), (1.0, 0.0)]
    right = "upper_arm.R"
    left = "upper_arm.L"
    fore_right = "forearm.R"
    fore_left = "forearm.L"

    profiles = {
        "listen": {
            "head": [(0.0, 0.0), (0.38, -0.05), (0.58, 0.015), (1.0, 0.0)],
            "torso": neutral, "spine": neutral,
        },
        "explain": {
            "head": [(0.0, 0.0), (0.2, -0.035), (0.55, 0.025), (1.0, 0.0)],
            "torso": [(0.0, 0.0), (0.45, -0.025), (1.0, 0.0)],
            right: [(0.0, 0.0), (0.18, -0.10), (0.48, -0.24), (0.72, -0.15), (1.0, 0.0)],
            fore_right: [(0.0, 0.0), (0.24, 0.08), (0.55, 0.16), (0.82, 0.06), (1.0, 0.0)],
        },
        "point": {
            "head": [(0.0, 0.0), (0.20, -0.09), (0.62, -0.06), (1.0, 0.0)],
            "torso": [(0.0, 0.0), (0.28, -0.045), (0.75, -0.025), (1.0, 0.0)],
            right: [(0.0, 0.0), (0.18, -0.32), (0.34, -0.42), (0.78, -0.40), (1.0, 0.0)],
            fore_right: [(0.0, 0.0), (0.22, 0.18), (0.78, 0.18), (1.0, 0.0)],
        },
        "walk": {
            "head": [(0.0, 0.0), (0.25, 0.015), (0.50, -0.015), (0.75, 0.015), (1.0, 0.0)],
            "torso": [(0.0, 0.0), (0.25, 0.025), (0.50, 0.0), (0.75, -0.025), (1.0, 0.0)],
            "thigh.L": [(0.0, -0.30), (0.25, 0.30), (0.50, -0.30), (0.75, 0.30), (1.0, -0.30)],
            "thigh.R": [(0.0, 0.30), (0.25, -0.30), (0.50, 0.30), (0.75, -0.30), (1.0, 0.30)],
            "shin.L": [(0.0, 0.25), (0.25, -0.18), (0.50, 0.25), (0.75, -0.18), (1.0, 0.25)],
            "shin.R": [(0.0, -0.18), (0.25, 0.25), (0.50, -0.18), (0.75, 0.25), (1.0, -0.18)],
            right: [(0.0, 0.12), (0.25, -0.12), (0.50, 0.12), (0.75, -0.12), (1.0, 0.12)],
            left: [(0.0, -0.12), (0.25, 0.12), (0.50, -0.12), (0.75, 0.12), (1.0, -0.12)],
        },
        "sad": {
            "head": [(0.0, 0.0), (0.24, 0.10), (0.52, 0.13), (0.82, 0.08), (1.0, 0.04)],
            "torso": [(0.0, 0.0), (0.3, 0.055), (0.7, 0.08), (1.0, 0.05)],
            left: [(0.0, 0.0), (0.40, 0.08), (1.0, 0.06)],
            right: [(0.0, 0.0), (0.40, -0.08), (1.0, -0.06)],
        },
        "greet": {
            "head": [(0.0, 0.0), (0.18, -0.10), (0.65, -0.07), (1.0, 0.0)],
            "torso": [(0.0, 0.0), (0.30, -0.025), (1.0, 0.0)],
            right: [(0.0, 0.0), (0.18, -0.40), (0.40, -0.48), (0.62, -0.36), (0.82, -0.48), (1.0, 0.0)],
            fore_right: [(0.0, 0.0), (0.18, 0.22), (0.4, -0.10), (0.62, 0.22), (0.82, -0.10), (1.0, 0.0)],
        },
        "react": {
            "head": [(0.0, 0.0), (0.20, -0.16), (0.42, -0.08), (0.72, 0.05), (1.0, 0.0)],
            "torso": [(0.0, 0.0), (0.2, -0.09), (0.48, 0.04), (1.0, 0.0)],
            left: [(0.0, 0.0), (0.2, 0.28), (0.5, 0.38), (0.8, 0.22), (1.0, 0.0)],
            right: [(0.0, 0.0), (0.2, -0.28), (0.5, -0.38), (0.8, -0.22), (1.0, 0.0)],
            fore_left: [(0.0, 0.0), (0.25, -0.12), (0.7, 0.10), (1.0, 0.0)],
            fore_right: [(0.0, 0.0), (0.25, 0.12), (0.7, -0.10), (1.0, 0.0)],
        },
        "ponder": {
            "head": [(0.0, 0.0), (0.2, -0.11), (0.58, -0.08), (1.0, 0.02)],
            "torso": neutral, "spine": neutral,
            right: [(0.0, 0.0), (0.28, -0.25), (0.72, -0.22), (1.0, 0.0)],
            fore_right: [(0.0, 0.0), (0.32, 0.28), (0.76, 0.18), (1.0, 0.0)],
        },
        "reassure": {
            "head": [(0.0, 0.0), (0.28, -0.08), (0.70, -0.04), (1.0, 0.0)],
            "torso": [(0.0, 0.0), (0.35, -0.035), (0.85, 0.0), (1.0, 0.0)],
            left: [(0.0, 0.0), (0.25, 0.22), (0.70, 0.18), (1.0, 0.0)],
            fore_left: [(0.0, 0.0), (0.3, -0.1), (0.75, 0.02), (1.0, 0.0)],
        },
        "laugh": {
            "head": [(0.0, 0.0), (0.16, -0.10), (0.34, 0.02), (0.52, -0.09), (0.72, 0.02), (1.0, 0.0)],
            "torso": [(0.0, 0.0), (0.18, -0.035), (0.36, 0.02), (0.55, -0.035), (0.75, 0.015), (1.0, 0.0)],
            right: [(0.0, 0.0), (0.18, -0.18), (0.40, -0.10), (0.62, -0.20), (0.84, -0.08), (1.0, 0.0)],
            left: [(0.0, 0.0), (0.18, 0.18), (0.40, 0.10), (0.62, 0.20), (0.84, 0.08), (1.0, 0.0)],
            fore_right: [(0.0, 0.0), (0.25, 0.12), (0.54, 0.18), (0.80, 0.08), (1.0, 0.0)],
            fore_left: [(0.0, 0.0), (0.25, -0.12), (0.54, -0.18), (0.80, -0.08), (1.0, 0.0)],
        },
        "speak": {
            "head": [(0.0, 0.0), (0.24, -0.025), (0.50, 0.018), (0.76, -0.025), (1.0, 0.0)],
            "torso": neutral,
            right: [(0.0, 0.0), (0.22, -0.045), (0.52, -0.08), (0.82, -0.04), (1.0, 0.0)],
        },
    }
    profile = profiles.get(action, profiles["listen"])
    return {name: curve_frames(points, frame_count) for name, points in profile.items()}


def apply_action(armature, action, frame_count):
    curves = action_curves(action, frame_count, armature.name)
    torso_name = bone_name(armature, ("torso", "spine"))
    for name, points in curves.items():
        target = torso_name if name in ("torso", "spine") else name
        if target and armature.pose.bones.get(target):
            put_bone_pose(armature, target, [(frame, value) for frame, value in points])
    # Add breathing to otherwise static rigs, but keep its amplitude below the scene action.
    breathing = curve_frames([(0.0, 0.0), (0.5, 0.012), (1.0, 0.0)], frame_count)
    if torso_name and torso_name not in curves:
        put_bone_pose(armature, torso_name, breathing)


def apply_emotion(armature, emotion, frame_count, lipsync=None):
    head = armature.pose.bones.get("head")
    if head is None:
        raise RuntimeError("Character rig has no head bone; cannot drive facial animation.")
    emotion = emotion if emotion in EMOTION_VALUES else "neutral"
    package23 = all(name in head for name in ("eyes", "brows", "mouth", "emotion"))
    frames = [1, max(1, frame_count // 2), frame_count]

    if package23:
        eye_index, brow_index, mouth_index = PACKAGE23_FACE[emotion]
        if lipsync:
            put_property(head, "emotion", -1, 1)
            put_property(head, "eyes", eye_index, 1)
            put_property(head, "brows", brow_index, 1)
            put_property(head, "mouth", mouth_index, 1)
        else:
            put_property(head, "emotion", EMOTION_VALUES[emotion], 1)
            put_property(head, "emotion", EMOTION_VALUES[emotion], frame_count)
    elif "emotion_preset" in head:
        eye_index, brow_index, mouth_index = LEGACY_FACE[emotion]
        if lipsync:
            put_property(head, "emotion_preset", -1, 1)
            put_property(head, "eye_index", eye_index, 1)
            put_property(head, "brow_index", brow_index, 1)
            put_property(head, "mouth_index", mouth_index, 1)
        else:
            legacy_preset = {
                "neutral": 0, "joy": 1, "surprise": 2, "sad": 3,
                "annoyed": 3, "fear": 2, "curious": 2, "laugh": 1, "concerned": 3
            }[emotion]
            put_property(head, "emotion_preset", legacy_preset, 1)
            put_property(head, "emotion_preset", legacy_preset, frame_count)
    else:
        raise RuntimeError(f"Character rig {armature.name} has no supported facial controls.")

    if lipsync:
        if package23:
            mapping = PACKAGE23_VISEMES
            prop = "mouth"
        else:
            mapping = LEGACY_VISEMES
            prop = "mouth_index"
        cue_count = 0
        for cue in lipsync.get("mouthCues", []):
            shape = mapping.get(str(cue.get("value", "X")).upper(), mapping["X"])
            start = frame_at(float(cue.get("start", 0.0)) / max(0.001, float(lipsync["metadata"]["duration"])), frame_count)
            end = frame_at(float(cue.get("end", 0.0)) / max(0.001, float(lipsync["metadata"]["duration"])), frame_count)
            put_property(head, prop, shape, start)
            put_property(head, prop, shape, end)
            cue_count += 1
        if cue_count == 0:
            raise RuntimeError("Rhubarb lip-sync file contains no mouth cues.")
        put_property(head, prop, mapping["X"], frame_count)
    return {
        "rig_family": "package23" if package23 else "legacy",
        "emotion": emotion,
        "viseme_cues": len(lipsync.get("mouthCues", [])) if lipsync else 0,
    }



def is_complete_png(path):
    """Check PNG signature and IEND trailer without decoding the image."""
    try:
        if path.stat().st_size < 128:
            return False
        with path.open("rb") as source:
            header = source.read(24)
            source.seek(-12, 2)
            trailer = source.read(12)
        return (
            len(header) == 24
            and header[:8] == b"\x89PNG\r\n\x1a\n"
            and header[12:16] == b"IHDR"
            and struct.unpack(">II", header[16:24])[0] > 0
            and struct.unpack(">II", header[16:24])[1] > 0
            and trailer == b"\x00\x00\x00\x00IEND\xaeB`\x82"
        )
    except (OSError, struct.error):
        return False

def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(args) < 2:
        raise SystemExit(
            "Usage: render_rigged_character.py -- <actor_id> <output_dir> "
            "[action] [emotion] [frame_count] [lipsync.json|-]"
        )
    actor_id, output_dir = args[:2]
    action = args[2] if len(args) > 2 else "listen"
    emotion = args[3] if len(args) > 3 else "neutral"
    frame_count = int(args[4]) if len(args) > 4 else DEFAULT_FRAMES
    lipsync_arg = args[5] if len(args) > 5 else "-"
    render_fps = int(args[6]) if len(args) > 6 else FPS
    lipsync_path = Path(lipsync_arg) if lipsync_arg != "-" else None
    if not 1 <= render_fps <= FPS:
        raise RuntimeError(f"{actor_id}: render_fps must be between 1 and {FPS}, got {render_fps}")
    if frame_count < 2:
        raise RuntimeError(f"{actor_id}: frame_count must be at least 2, got {frame_count}")
    lipsync = None
    if lipsync_path:
        if not lipsync_path.is_file():
            raise RuntimeError(f"{actor_id}: Rhubarb lipsync JSON does not exist: {lipsync_path}")
        lipsync = json.loads(lipsync_path.read_text(encoding="utf-8"))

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
    scale = min(1.0, 512.0 / max(width, height))
    scene.render.resolution_x = max(1, round(width * scale))
    scene.render.resolution_y = max(1, round(height * scale))
    scene.render.resolution_percentage = 100
    # Cut-out rigs are layered 2.5D performances; EEVEE retains their materials
    # and atlas textures without the saved Cycles path-tracing cost.
    scene.render.engine = "BLENDER_EEVEE"
    eevee = getattr(scene, "eevee", None)
    if eevee is not None:
        # Keep texture detail and transparent cutout edges while avoiding expensive
        # software-rendered shadow/AO passes on GitHub's llvmpipe runner.
        if hasattr(eevee, "taa_render_samples"):
            eevee.taa_render_samples = 2
        if hasattr(eevee, "use_raytracing"):
            eevee.use_raytracing = False
        for feature in ("use_gtao", "use_soft_shadows", "use_ssr", "use_volumetric_lights"):
            if hasattr(eevee, feature):
                setattr(eevee, feature, False)
    scene.render.fps = render_fps
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 1
    scene.render.film_transparent = True
    scene.render.use_file_extension = True
    scene.frame_start = 1
    scene.frame_end = frame_count
    scene.camera.data.dof.use_dof = False

    # Preserve the artwork and atlas overlays, but replace the generic loop with the
    # shot's own movement and the emotional state selected by its scene/dialogue metadata.
    armature.animation_data_clear()
    emotion_report = apply_emotion(armature, emotion, frame_count, lipsync)
    apply_action(armature, action, frame_count)

    rendered_now = 0
    resumed_frames = 0
    render_seconds = 0.0
    for frame in range(1, frame_count + 1):
        frame_path = output / f"frame_{frame:04d}.png"
        if is_complete_png(frame_path):
            resumed_frames += 1
            continue
        if frame_path.exists():
            frame_path.unlink()
        scene.frame_set(frame)
        scene.render.filepath = str(frame_path)
        render_started = time.monotonic()
        bpy.ops.render.render(write_still=True)
        render_seconds += time.monotonic() - render_started
        if not is_complete_png(frame_path):
            raise RuntimeError(f"{actor_id}: Blender wrote an incomplete PNG at frame {frame}")
        rendered_now += 1
        if rendered_now % 12 == 0:
            print(
                f"RIG_RENDER_CHECKPOINT actor={actor_id} rendered={rendered_now} "
                f"resumed={resumed_frames} total={frame_count}",
                flush=True,
            )

    report = {
        "actor": actor_id,
        "rig": armature.name,
        "action": action,
        "emotion": emotion,
        "fps": render_fps,
        "render_engine": scene.render.engine,
        "render_samples": getattr(getattr(scene, "eevee", None), "taa_render_samples", None),
        "frames": frame_count,
        "rendered_this_run": rendered_now,
        "render_seconds": round(render_seconds, 3),
        "render_seconds_per_frame": round(render_seconds / max(1, rendered_now), 3),
        "resumed_frames": resumed_frames,
        "duration_seconds": frame_count / render_fps,
        "render_size": [scene.render.resolution_x, scene.render.resolution_y],
        "alpha": "RGBA straight; transparent film background",
        "animated_controls": sorted(curves for curves in action_curves(action, frame_count, actor_id)),
        **emotion_report,
        "status": "rendered",
    }
    (output / "acting-pass.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("RIGGED_ACTOR_PASS", json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
