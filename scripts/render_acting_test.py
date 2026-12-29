#!/usr/bin/env python3
"""Apply Rhubarb mouth cues to the hooded presenter and render a 10-second diagnostic test."""
from __future__ import annotations
import json, math, subprocess, sys
from pathlib import Path
import bpy

ROOT = Path.cwd()
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if len(args) != 2:
    raise SystemExit("Usage: blender ... --python render_acting_test.py -- lipsync.json output.mp4")
cue_path, output_path = map(Path, args)
cues = json.loads(cue_path.read_text(encoding="utf-8"))
mouth = bpy.data.objects.get("LipSync_Mouth")
if mouth is None or mouth.data.shape_keys is None:
    raise RuntimeError("Presenter blend has no LipSync_Mouth shape keys")
keys = mouth.data.shape_keys.key_blocks
required = {"mouth_open", "mouth_round", "mouth_grin"}
if not required.issubset(keys.keys()):
    raise RuntimeError(f"Missing presenter mouth controls: {sorted(required-set(keys.keys()))}")

scene = bpy.context.scene
fps = scene.render.fps
duration = min(10.0, float(cues.get("metadata", {}).get("duration", 10.0)))
end_frame = max(2, round(duration * fps))
scene.frame_start, scene.frame_end = 1, end_frame
# Rhubarb's A-H/X mouth shapes are mapped to the presenter's available blendshapes.
# A neutral mouth remains the base; each cue receives a two-frame eased transition.
mapping = {
    "A": (0.95, 0.02, 0.00), "B": (0.72, 0.04, 0.00),
    "C": (0.18, 0.72, 0.00), "D": (0.38, 0.08, 0.00),
    "E": (0.18, 0.10, 0.45), "F": (0.22, 0.88, 0.00),
    "G": (0.48, 0.05, 0.12), "H": (0.12, 0.02, 0.08),
    "X": (0.00, 0.00, 0.00),
}
for name in required:
    keys[name].value = 0.0
    keys[name].keyframe_insert(data_path="value", frame=1)
def set_pose(frame, values):
    for name, value in zip(("mouth_open", "mouth_round", "mouth_grin"), values):
        block = keys[name]
        block.value = float(value)
        block.keyframe_insert(data_path="value", frame=max(1, min(end_frame, frame)))

for cue in cues.get("mouthCues", []):
    shape = cue.get("value", "X")
    target = mapping.get(shape, mapping["X"])
    start = max(1, round(float(cue["start"]) * fps) + 1)
    finish = max(start + 1, round(float(cue["end"]) * fps) + 1)
    neutral = mapping["X"]
    set_pose(start - 2, neutral)
    set_pose(start, target)
    set_pose(finish - 2, target)
    set_pose(finish, neutral)

# Add a camera-space diagnostic slate: frame, current viseme and acting emotion.
camera = scene.camera
font = bpy.data.curves.new("ActingDiagnosticText", type="FONT")
font.body = "ACTING TEST | emotion: calm / mysterious"
font.size = 0.045
font.extrude = 0
label = bpy.data.objects.new("ActingDiagnosticOverlay", font)
scene.collection.objects.link(label)
label.parent = camera
label.location = (-0.66, 0.91, -2.0)
label.rotation_euler = (0, 0, 0)
mat = bpy.data.materials.new("DiagnosticOverlayWhite")
mat.diffuse_color = (1, 1, 1, 1)
label.data.materials.append(mat)
# Frame number is rendered into a per-frame text object update.
scene["acting_test_emotion"] = "calm / mysterious"
scene["rhubarb_cue_count"] = len(cues.get("mouthCues", []))
for frame in range(1, end_frame + 1):
    seconds = (frame - 1) / fps
    active = "X"
    for cue in cues.get("mouthCues", []):
        if float(cue["start"]) <= seconds <= float(cue["end"]):
            active = cue.get("value", "X")
            break
    font.body = f"FRAME {frame:03d} | VISEME {active} | EMOTION CALM"
    font.keyframe_insert(data_path="body", frame=frame)

# Studio practical: a warm desk-lamp key and subtle film grain in the compositor.
lamp_data = bpy.data.lights.new("StudioDeskLamp", "AREA")
lamp_data.energy, lamp_data.color, lamp_data.shape, lamp_data.size = 180, (1.0, 0.66, 0.38), "DISK", 0.8
lamp = bpy.data.objects.new("StudioDeskLamp", lamp_data)
scene.collection.objects.link(lamp)
lamp.location = (-1.1, -2.2, 1.8)
lamp.rotation_euler = (math.radians(22), 0, math.radians(-18))
scene.use_nodes = True
nodes = scene.node_tree.nodes
links = scene.node_tree.links
rl = nodes.get("Render Layers") or nodes.new("CompositorNodeRLayers")
comp = nodes.get("Composite") or nodes.new("CompositorNodeComposite")
noise = nodes.new("CompositorNodeTexture")
tex = bpy.data.textures.new("SubtleRetroGrain", type="CLOUDS")
tex.noise_scale = 0.018
noise.texture = tex
mix = nodes.new("CompositorNodeMixRGB")
mix.blend_type = "OVERLAY"
mix.inputs[0].default_value = 0.035
links.new(rl.outputs["Image"], mix.inputs[1])
links.new(noise.outputs["Color"], mix.inputs[2])
links.new(mix.outputs["Image"], comp.inputs["Image"])

scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 768, 1152, 100
scene.render.fps = fps
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.film_transparent = False
scene.render.filepath = str(ROOT / "build/acting-test/frame_")
scene.render.image_settings.color_mode = "RGBA"
scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {x.identifier for x in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items} else "BLENDER_EEVEE"
scene.render.resolution_percentage = 100
bpy.ops.render.render(animation=True)
frames_dir = ROOT / "build/acting-test"
frames_dir.mkdir(parents=True, exist_ok=True)
subprocess.run(["ffmpeg","-y","-framerate",str(fps),"-i",str(frames_dir/"frame_%04d.png"),"-t",f"{end_frame/fps:.3f}","-c:v","libx264","-pix_fmt","yuv420p","-crf","18",str(output_path)],check=True)
print(json.dumps({"status":"rendered","frames":end_frame,"fps":fps,"viseme_cues":len(cues.get("mouthCues",[])),"output":str(output_path)},ensure_ascii=False))
