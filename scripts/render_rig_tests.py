"""blender -b --factory-startup --python scripts/render_rig_tests.py
Poses every built rig, keys each pose on the timeline, renders it and measures behaviour."""
import json, math
from pathlib import Path
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / 'production/rig-tests/pipeline'

def P(bones=None, ik=None, expression=0, mouth=None, hips=None):
    return {'bones': bones or {}, 'ik': ik or {}, 'expression': expression,
            'mouth': expression if mouth is None else mouth, 'hips': hips or (0, 0)}

COMMON = {'neutral': P(), 'head_tilt_left': P({'head': 12}), 'head_tilt_right': P({'head': -12}),
          'arm_R_move': P({'upper_arm.R': 22, 'forearm.R': 25, 'hand.R': 15}),
          'arm_L_move': P({'upper_arm.L': -22, 'forearm.L': -30, 'hand.L': -15}),
          'leg_move': P({'thigh.L': 14, 'shin.L': -18}), 'ik_hand_R': P(ik={'forearm.R': (0.25, -0.25)})}
EXTRA = {
    'modern-matroskin': {'tail_swish': P({'tail': 15, 'tail.tip': 22})},
    'test-dummy': {'ik_hand_R': P(ik={'forearm.R': (0.25, 0.25)}),
                   'smile': P(expression=1), 'surprise': P(expression=2), 'sad': P({'head': -8}, expression=3),
                   'angry': P(expression=4), 'talk_A': P(mouth=5), 'talk_O': P(mouth=6), 'talk_E': P(mouth=7),
                   'walk_1': P({'thigh.L': 28, 'shin.L': -8, 'thigh.R': -25, 'shin.R': -12, 'upper_arm.L': -22, 'upper_arm.R': -22}),
                   'walk_2': P({'thigh.L': 3, 'thigh.R': 10, 'shin.R': -55}, hips=(0, 0.08)),
                   'walk_3': P({'thigh.L': -25, 'shin.L': -12, 'thigh.R': 28, 'shin.R': -8, 'upper_arm.L': 22, 'upper_arm.R': 22}),
                   'walk_4': P({'thigh.R': 3, 'thigh.L': 10, 'shin.L': -55}, hips=(0, 0.08))}}

def apply(arm, pose):
    for pb in arm.pose.bones:
        pb.rotation_euler = (0, 0, 0)
        pb.location = (0, 0, 0)
    for n, deg in pose['bones'].items():
        arm.pose.bones[n].rotation_euler.z = math.radians(deg)
    for key in [k for k in arm.keys() if k.startswith('ik_')]:
        arm[key] = 0.0
    for lower, (dx, dz) in pose['ik'].items():
        pb = arm.pose.bones['ik_' + lower]
        arm['ik_' + lower] = 1.0
        pb.location = pb.bone.matrix_local.to_3x3().inverted() @ Vector((dx, 0, dz))
    hips = arm.pose.bones['hips']
    hips.location = hips.bone.matrix_local.to_3x3().inverted() @ Vector((pose['hips'][0], 0, pose['hips'][1]))
    arm['expression'], arm['mouth'] = pose['expression'], pose['mouth']
    arm.update_tag()
    bpy.context.view_layer.update()

def vertices():
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in sorted(bpy.context.scene.objects, key=lambda o: o.name):
        if o.type == 'MESH':
            ev = o.evaluated_get(dg)
            pts += [ev.matrix_world @ v.co for v in ev.data.vertices]
    return pts

def run(actor, blend):
    bpy.ops.wm.open_mainfile(filepath=str(ROOT / blend))
    scene = bpy.context.scene
    arm = scene.objects[actor + '_RIG']
    out = TESTS / actor
    out.mkdir(parents=True, exist_ok=True)
    poses = dict(COMMON, **EXTRA.get(actor, {}))
    results, checks, rest = {}, {}, None
    for index, (name, pose) in enumerate(poses.items()):
        frame = index * 6 + 1
        scene.frame_set(frame)
        apply(arm, pose)
        # key before rendering, otherwise render re-evaluates earlier keys over this pose
        for pb in arm.pose.bones:
            pb.keyframe_insert('rotation_euler')
            pb.keyframe_insert('location')
        for key in ['expression', 'mouth'] + [k for k in arm.keys() if k.startswith('ik_')]:
            arm.keyframe_insert('["%s"]' % key)
        scene.frame_set(frame)
        scene.timeline_markers.new(name, frame=frame)
        pts = vertices()
        rest = rest or pts
        moved = max((a - b).length for a, b in zip(pts, rest))
        if pose['bones'] or pose['ik']:
            checks['deforms:' + name] = {'ok': moved > 0.04, 'max_displacement': round(moved, 3)}
        for lower in pose['ik']:
            dist = (arm.pose.bones[lower].tail - arm.pose.bones['ik_' + lower].head).length
            checks['ik:' + name] = {'ok': dist < 0.08, 'distance': round(dist, 3)}
        pivots = {}
        for b in arm.pose.bones:
            if b.name.startswith(('upper_arm', 'forearm', 'thigh', 'shin', 'head')):
                co = world_to_camera_view(scene, scene.camera, arm.matrix_world @ b.head)
                pivots[b.name] = (co.x * 600, (1 - co.y) * 600)
        results[name] = {'pivots': pivots}
        scene.render.filepath = str(out / (name + '.png'))
        bpy.ops.render.render(write_still=True)
    scene.frame_end = (len(poses) - 1) * 6 + 1
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / blend))
    arm.animation_data.action = None
    apply(arm, P({'head': 170}))
    head = arm.pose.bones['head']
    posed = (head.parent.matrix.inverted() @ head.matrix).to_quaternion()
    base = (head.parent.bone.matrix_local.inverted() @ head.bone.matrix_local).to_quaternion()
    angle = math.degrees(posed.rotation_difference(base).angle)
    angle = min(angle, 360 - angle)
    checks['limit:head'] = {'ok': angle < 31, 'requested': 170, 'actual': round(angle, 1)}
    (out / 'results.json').write_text(json.dumps({'poses': results, 'checks': checks}, indent=1))

for actor, info in json.loads((ROOT / 'production/reports/rig-build.json').read_text())['built'].items():
    run(actor, info['blend'])
