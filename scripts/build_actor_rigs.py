#!/usr/bin/env python3
"""Build original-art 2D actor rigs in Blender: body deformation + face controls + acting pass.

Run in Blender background:
  blender --background --factory-startup --python scripts/build_actor_rigs.py

The source drawings remain the base texture. Facial overlays are restrained, hand-calibrated
controls; they do not replace the original character artwork with generated lookalikes.
"""
import bpy
import json
import math
import os
import sys
from pathlib import Path
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
PREPARED = ROOT / "production/assets/characters/prepared"
OUT = ROOT / "production/actor-rigs"
FPS = 24
FRAME_END = 96

# Coordinates are normalized with origin at bottom-left. Face positions were calibrated
# against the project's original Soviet artwork, not shared across character templates.
ACTORS = {
    "fyodor": {
        "file": "fyodor.png", "display": "Фёдор",
        "face": {
            "head": (0.58, 0.77),
            "eyes": [(0.435, 0.812), (0.72, 0.812)],
            "eye_rx": 0.033, "eye_rz": 0.027,
            "skin": (0.91, 0.63, 0.52, 1), "iris": (0.19, 0.27, 0.36, 1),
            "mouth": (0.60, 0.733), "mouth_rx": 0.052, "mouth_rz": 0.021,
            "mouth_skin": (0.91, 0.63, 0.52, 1), "brow": (0.20, 0.12, 0.09, 1),
            "brow_width": 0.027, "brow_z": 0.018
        },
        "bones": [
            ("root", (0.50,0.12),(0.50,0.20),None,0.22),
            ("pelvis", (0.50,0.20),(0.50,0.36),"root",0.17),
            ("spine", (0.50,0.34),(0.50,0.60),"pelvis",0.18),
            ("neck", (0.50,0.59),(0.55,0.68),"spine",0.10),
            ("head", (0.55,0.65),(0.58,0.91),"neck",0.19),
            ("upper_arm.L", (0.36,0.59),(0.23,0.48),"spine",0.12),
            ("forearm.L", (0.23,0.48),(0.30,0.36),"upper_arm.L",0.10),
            ("hand.L", (0.30,0.36),(0.34,0.34),"forearm.L",0.07),
            ("upper_arm.R", (0.64,0.59),(0.78,0.48),"spine",0.12),
            ("forearm.R", (0.78,0.48),(0.70,0.36),"upper_arm.R",0.10),
            ("hand.R", (0.70,0.36),(0.66,0.34),"forearm.R",0.07),
            ("thigh.L", (0.45,0.24),(0.41,0.10),"pelvis",0.11),
            ("shin.L", (0.41,0.10),(0.39,0.025),"thigh.L",0.09),
            ("foot.L", (0.39,0.025),(0.31,0.02),"shin.L",0.07),
            ("thigh.R", (0.55,0.24),(0.59,0.10),"pelvis",0.11),
            ("shin.R", (0.59,0.10),(0.61,0.025),"thigh.R",0.09),
            ("foot.R", (0.61,0.025),(0.68,0.02),"shin.R",0.07)
        ],
        "acting": {"wave": "upper_arm.R", "head_tilt": -8}
    },
    "matroskin": {
        "file": "matroskin.png", "display": "Матроскин",
        "face": {
            "head": (0.59, 0.79),
            "eyes": [(0.555, 0.85), (0.65, 0.85)],
            "eye_rx": 0.027, "eye_rz": 0.032,
            "skin": (0.91, 0.90, 0.84, 1), "iris": (0.16, 0.43, 0.28, 1),
            "mouth": (0.64, 0.765), "mouth_rx": 0.040, "mouth_rz": 0.026,
            "mouth_skin": (0.93, 0.91, 0.84, 1), "brow": (0.10, 0.10, 0.09, 1),
            "brow_width": 0.024, "brow_z": 0.018
        },
        "bones": [
            ("root", (0.50,0.11),(0.50,0.20),None,0.18),
            ("pelvis", (0.50,0.20),(0.50,0.34),"root",0.17),
            ("spine", (0.50,0.33),(0.53,0.55),"pelvis",0.17),
            ("neck", (0.53,0.54),(0.56,0.64),"spine",0.09),
            ("head", (0.56,0.62),(0.59,0.92),"neck",0.19),
            ("upper_arm.L", (0.39,0.54),(0.28,0.43),"spine",0.10),
            ("forearm.L", (0.28,0.43),(0.22,0.35),"upper_arm.L",0.08),
            ("hand.L", (0.22,0.35),(0.21,0.32),"forearm.L",0.06),
            ("upper_arm.R", (0.68,0.55),(0.78,0.43),"spine",0.10),
            ("forearm.R", (0.78,0.43),(0.83,0.34),"upper_arm.R",0.08),
            ("hand.R", (0.83,0.34),(0.84,0.31),"forearm.R",0.06),
            ("thigh.L", (0.45,0.29),(0.39,0.13),"pelvis",0.10),
            ("shin.L", (0.39,0.13),(0.32,0.05),"thigh.L",0.08),
            ("foot.L", (0.32,0.05),(0.25,0.04),"shin.L",0.06),
            ("thigh.R", (0.55,0.29),(0.60,0.13),"pelvis",0.10),
            ("shin.R", (0.60,0.13),(0.68,0.05),"thigh.R",0.08),
            ("foot.R", (0.68,0.05),(0.76,0.04),"shin.R",0.06),
            ("tail", (0.38,0.24),(0.10,0.16),"pelvis",0.13)
        ],
        "acting": {"wave": "upper_arm.R", "head_tilt": 6}
    },
    "sharik": {
        "file": "sharik.png", "display": "Шарик",
        "face": {
            "head": (0.46, 0.73),
            "eyes": [(0.423, 0.77), (0.478, 0.775)],
            "eye_rx": 0.022, "eye_rz": 0.037,
            "skin": (0.39, 0.22, 0.12, 1), "iris": (0.12, 0.34, 0.59, 1),
            "mouth": (0.47, 0.65), "mouth_rx": 0.055, "mouth_rz": 0.045,
            "mouth_skin": (0.72, 0.47, 0.27, 1), "brow": (0.16, 0.09, 0.05, 1),
            "brow_width": 0.023, "brow_z": 0.024
        },
        "bones": [
            ("root", (0.50,0.08),(0.50,0.16),None,0.18),
            ("pelvis", (0.50,0.16),(0.50,0.30),"root",0.17),
            ("spine", (0.50,0.28),(0.50,0.52),"pelvis",0.19),
            ("neck", (0.50,0.50),(0.48,0.64),"spine",0.10),
            ("head", (0.48,0.60),(0.46,0.88),"neck",0.21),
            ("upper_arm.L", (0.36,0.52),(0.20,0.50),"spine",0.12),
            ("forearm.L", (0.20,0.50),(0.08,0.49),"upper_arm.L",0.10),
            ("hand.L", (0.08,0.49),(0.04,0.50),"forearm.L",0.07),
            ("upper_arm.R", (0.64,0.52),(0.81,0.50),"spine",0.12),
            ("forearm.R", (0.81,0.50),(0.93,0.49),"upper_arm.R",0.10),
            ("hand.R", (0.93,0.49),(0.97,0.50),"forearm.R",0.07),
            ("thigh.L", (0.45,0.20),(0.40,0.08),"pelvis",0.10),
            ("shin.L", (0.40,0.08),(0.37,0.02),"thigh.L",0.08),
            ("foot.L", (0.37,0.02),(0.30,0.02),"shin.L",0.06),
            ("thigh.R", (0.55,0.20),(0.61,0.08),"pelvis",0.10),
            ("shin.R", (0.61,0.08),(0.64,0.02),"thigh.R",0.08),
            ("foot.R", (0.64,0.02),(0.72,0.02),"shin.R",0.06),
            ("tail", (0.42,0.18),(0.20,0.13),"pelvis",0.11)
        ],
        "acting": {"wave": "upper_arm.R", "head_tilt": -5}
    },
    "pechkin": {
        "file": "pechkin.png", "display": "Печкин",
        "face": {
            "head": (0.64, 0.79),
            "eyes": [(0.637, 0.83), (0.661, 0.83)],
            "eye_rx": 0.013, "eye_rz": 0.019,
            "skin": (0.83, 0.64, 0.48, 1), "iris": (0.18, 0.22, 0.28, 1),
            "mouth": (0.64, 0.765), "mouth_rx": 0.028, "mouth_rz": 0.025,
            "mouth_skin": (0.83, 0.64, 0.48, 1), "brow": (0.22, 0.17, 0.13, 1),
            "brow_width": 0.018, "brow_z": 0.012
        },
        "bones": [
            ("root", (0.66,0.10),(0.66,0.18),None,0.16),
            ("pelvis", (0.66,0.18),(0.66,0.34),"root",0.16),
            ("spine", (0.66,0.32),(0.66,0.58),"pelvis",0.16),
            ("neck", (0.66,0.56),(0.65,0.67),"spine",0.09),
            ("head", (0.65,0.64),(0.64,0.91),"neck",0.17),
            ("upper_arm.L", (0.59,0.57),(0.49,0.42),"spine",0.10),
            ("forearm.L", (0.49,0.42),(0.47,0.30),"upper_arm.L",0.08),
            ("hand.L", (0.47,0.30),(0.46,0.26),"forearm.L",0.06),
            ("upper_arm.R", (0.73,0.57),(0.82,0.44),"spine",0.10),
            ("forearm.R", (0.82,0.44),(0.85,0.32),"upper_arm.R",0.08),
            ("hand.R", (0.85,0.32),(0.85,0.28),"forearm.R",0.06),
            ("thigh.L", (0.60,0.26),(0.57,0.10),"pelvis",0.09),
            ("shin.L", (0.57,0.10),(0.55,0.02),"thigh.L",0.07),
            ("thigh.R", (0.71,0.26),(0.74,0.10),"pelvis",0.09),
            ("shin.R", (0.74,0.10),(0.77,0.02),"thigh.R",0.07)
        ],
        "acting": {"wave": "upper_arm.L", "head_tilt": 4}
    }
}

# Modern designs reuse the same per-character anatomical rig layout as a starting
# point, but load their own original prepared artwork and save to separate projects.
# Facial landmarks remain provisional and must be visually calibrated per source.
for _name in ("fyodor", "matroskin", "sharik", "pechkin"):
    _modern = dict(ACTORS[_name])
    _modern["file"] = _name + ".png"
    _modern["era"] = "modern"
    _modern["display"] = _modern["display"] + " (современный)"
    ACTORS[_name + "_modern"] = _modern
    ACTORS[_name]["era"] = "soviet"
    ACTORS[_name]["display"] = ACTORS[_name]["display"] + " (советский)"

def reset_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablocks in (bpy.data.meshes, bpy.data.curves, bpy.data.armatures,
                       bpy.data.materials, bpy.data.images, bpy.data.cameras,
                       bpy.data.lights, bpy.data.actions):
        pass

def xyz(u, v, width, height, y=0.0):
    return ((u - 0.5) * width, y, (v - 0.5) * height)

def emission_material(name, rgba):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = rgba
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    em = nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = rgba
    mat.node_tree.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat

def make_plane_mesh(image, width, height, nx=42, nz=66):
    verts, faces = [], []
    for iz in range(nz + 1):
        v = iz / nz
        for ix in range(nx + 1):
            u = ix / nx
            verts.append(xyz(u, v, width, height))
    for iz in range(nz):
        for ix in range(nx):
            a = iz * (nx + 1) + ix
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    mesh = bpy.data.meshes.new("Original_Artwork_Puppet_Mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    uv = mesh.uv_layers.new(name="OriginalArtworkUV")
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            vi = mesh.loops[li].vertex_index
            uv.data[li].uv = ((vi % (nx + 1)) / nx, (vi // (nx + 1)) / nz)
    return mesh

def make_armature(actor, width, height):
    arm_data = bpy.data.armatures.new(actor + "_Actor_Armature")
    arm = bpy.data.objects.new(actor + "_ACTOR_RIG", arm_data)
    bpy.context.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    edit = {}
    specs = ACTORS[actor]["bones"]
    for name, head, tail, parent, radius in specs:
        bone = arm_data.edit_bones.new(name)
        bone.head = xyz(head[0], head[1], width, height)
        bone.tail = xyz(tail[0], tail[1], width, height)
        bone.use_deform = True
        edit[name] = bone
    for name, head, tail, parent, radius in specs:
        if parent:
            edit[name].parent = edit[parent]
            edit[name].use_connect = False
    # Additional non-deforming face controls are parented to the head bone.
    f = ACTORS[actor]["face"]
    face_controls = [
        ("face_eye.L", f["eyes"][0], (0, 0.025)),
        ("face_eye.R", f["eyes"][1], (0, 0.025)),
        ("face_brow.L", f["eyes"][0], (0, 0.06)),
        ("face_brow.R", f["eyes"][1], (0, 0.06)),
        ("face_jaw", f["mouth"], (0, -0.04)),
        ("face_gaze", f["head"], (0, 0.03))
    ]
    for name, pos, delta in face_controls:
        b = arm_data.edit_bones.new(name)
        b.head = xyz(pos[0], pos[1], width, height)
        b.tail = xyz(pos[0] + delta[0], pos[1] + delta[1], width, height)
        b.parent = edit["head"]
        b.use_deform = False
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.show_in_front = True
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
    return arm, specs

def assign_weights(mesh, puppet, specs, width, height):
    segments = {}
    for name, head, tail, parent, radius in specs:
        segments[name] = (Vector(xyz(head[0], head[1], width, height)),
                          Vector(xyz(tail[0], tail[1], width, height)), radius)
    groups = {name: puppet.vertex_groups.new(name=name) for name, *_ in specs}
    for v in mesh.vertices:
        p = Vector(v.co)
        scores = []
        for name, (a, b, radius) in segments.items():
            ab = b - a
            t = max(0.0, min(1.0, (p-a).dot(ab) / max(ab.length_squared, 1e-8)))
            d = (p - (a + t*ab)).length
            score = math.exp(-((d / max(radius * width, 0.025)) ** 2) * 0.5)
            if score > 0.015:
                scores.append((name, score))
        if not scores:
            groups["root"].add([v.index], 1.0, "REPLACE")
            continue
        scores.sort(key=lambda item: item[1], reverse=True)
        scores = scores[:4]
        total = sum(s for _, s in scores)
        for name, score in scores:
            weight = score / total
            if weight > 0.015:
                groups[name].add([v.index], weight, "REPLACE")

def attach_to_bone(obj, arm, bone_name):
    world = obj.matrix_world.copy()
    obj.parent = arm
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    bpy.context.view_layer.update()
    obj.matrix_world = world

def circle_object(name, rx, rz, color, y=-0.03, vertices=32, outline=None, outline_width=0.003):
    verts = [(0.0, y, 0.0)]
    for i in range(vertices):
        a = (2.0 * math.pi * i) / vertices
        verts.append((rx * math.cos(a), y, rz * math.sin(a)))
    faces = []
    for i in range(vertices):
        faces.append((0, i + 1, ((i + 1) % vertices) + 1))
    mesh = bpy.data.meshes.new(name + "_Mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(emission_material(name + "_Material", color))
    if outline:
        obj.data.materials.append(emission_material(name + "_Outline", outline))
        # Outline as a separate curve keeps the mesh's filled shape crisp.
        curve = bpy.data.curves.new(name + "_OutlineCurve", "CURVE")
        curve.dimensions = "3D"
        curve.bevel_depth = outline_width
        curve.bevel_resolution = 2
        spline = curve.splines.new("POLY")
        spline.points.add(vertices)
        for i in range(vertices):
            a = (2.0 * math.pi * i) / vertices
            spline.points[i].co = (rx * math.cos(a), y - 0.001, rz * math.sin(a), 1)
        spline.points[-1].co = spline.points[0].co
        curve_obj = bpy.data.objects.new(name + "_Outline", curve)
        bpy.context.collection.objects.link(curve_obj)
        curve_obj.data.materials.append(emission_material(name + "_OutlineMaterial", outline))
        return obj, curve_obj
    return obj, None

def curve_line(name, points, color, thickness=0.003):
    curve = bpy.data.curves.new(name + "_Curve", "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 12
    curve.bevel_depth = thickness
    curve.bevel_resolution = 3
    spline = curve.splines.new("POLY")
    spline.points.add(len(points)-1)
    for i, point in enumerate(points):
        spline.points[i].co = (point[0], point[1], point[2], 1)
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(emission_material(name + "_Material", color))
    return obj

def build_face(actor, arm, width, height):
    f = ACTORS[actor]["face"]
    head_u, head_v = f["head"]
    anchor = bpy.data.objects.new(actor + "_FACE_ANCHOR", None)
    bpy.context.collection.objects.link(anchor)
    anchor.location = xyz(head_u, head_v, width, height, -0.02)
    attach_to_bone(anchor, arm, "head")
    parts = {"eyes": [], "lids": [], "brows": [], "irises": [], "mouth": None}

    def local(u, v):
        return ((u-head_u)*width, 0.0, (v-head_v)*height)

    for i, (u, v) in enumerate(f["eyes"]):
        side = "L" if i == 0 else "R"
        dx, _, dz = local(u, v)
        rx, rz = f["eye_rx"] * width, f["eye_rz"] * height
        # A tiny colour-matched mask removes the original painted eye before the new
        # control is laid over it; it stays inside the character's existing face contour.
        patch, _ = circle_object(actor+"_EyePatch_"+side, rx*1.55, rz*1.52, f["skin"], y=-0.012)
        patch.location = (dx, -0.006, dz)
        patch.parent = anchor
        white, outline = circle_object(actor+"_EyeWhite_"+side, rx, rz, (0.97,0.96,0.91,1),
                                       y=-0.025, outline=(0.12,0.10,0.09,1), outline_width=0.0025*width)
        white.location = (dx, -0.012, dz)
        white.parent = anchor
        if outline:
            outline.location = white.location
            outline.parent = anchor
        iris, _ = circle_object(actor+"_Iris_"+side, rx*0.43, rz*0.61, f["iris"], y=-0.04,
                                outline=(0.10,0.09,0.08,1), outline_width=0.0017*width)
        iris.location = (dx, -0.020, dz)
        iris.parent = anchor
        pupil, _ = circle_object(actor+"_Pupil_"+side, rx*0.18, rz*0.39, (0.025,0.023,0.02,1), y=-0.05)
        pupil.location = (dx, -0.027, dz)
        pupil.parent = anchor
        highlight, _ = circle_object(actor+"_EyeGlint_"+side, rx*0.12, rz*0.15, (1,1,1,1), y=-0.06)
        highlight.location = (dx-rx*0.12, -0.034, dz+rz*0.24)
        highlight.parent = anchor
        lid, _ = circle_object(actor+"_BlinkLid_"+side, rx*1.04, rz*1.05, f["skin"], y=-0.075)
        lid.location = (dx, -0.04, dz)
        lid.parent = anchor
        lid.scale = (1, 1, 0.001)
        parts["eyes"].append(white)
        parts["lids"].append(lid)
        parts["irises"].append(iris)
        # Brow is a curve above the original eye. Different angles are keyed per emotion.
        brow_z = dz + rz*1.55
        brow_obj = curve_line(actor+"_Brow_"+side,
            [(dx-rx*1.05,-0.05,brow_z-rz*0.12),
             (dx,-0.05,brow_z+rz*0.12),
             (dx+rx*1.05,-0.05,brow_z-rz*0.05)],
            f["brow"], thickness=f["brow_width"]*width*0.055)
        brow_obj.parent = anchor
        parts["brows"].append(brow_obj)

    mu, mv = f["mouth"]
    mx, _, mz = local(mu, mv)
    mrx, mrz = f["mouth_rx"]*width, f["mouth_rz"]*height
    patch, _ = circle_object(actor+"_MouthPatch", mrx*1.45, mrz*1.55, f["mouth_skin"], y=-0.03)
    patch.location = (mx,-0.035,mz)
    patch.parent = anchor
    mouth, _ = circle_object(actor+"_MouthInterior", mrx, mrz, (0.20,0.035,0.045,1),
                             y=-0.055, outline=(0.12,0.055,0.045,1), outline_width=0.002*width)
    mouth.location = (mx,-0.045,mz)
    mouth.parent = anchor
    tongue, _ = circle_object(actor+"_Tongue", mrx*0.55, mrz*0.24, (0.73,0.16,0.22,1), y=-0.07)
    tongue.location = (mx,-0.055,mz-mrz*0.50)
    tongue.parent = anchor
    teeth, _ = circle_object(actor+"_Teeth", mrx*0.52, mrz*0.16, (0.98,0.96,0.88,1), y=-0.08)
    teeth.location = (mx,-0.060,mz+mrz*0.48)
    teeth.parent = anchor
    mouth.scale.z = 0.32
    tongue.scale.z = 0.001
    teeth.scale.z = 0.001
    parts["mouth"] = mouth
    parts["tongue"] = tongue
    parts["teeth"] = teeth
    parts["anchor"] = anchor
    return parts

def key_pose(arm, frame, bone, rotation=None, location=None, scale=None):
    pb = arm.pose.bones.get(bone)
    if not pb:
        return
    if rotation is not None:
        pb.rotation_euler = rotation
        pb.keyframe_insert(data_path="rotation_euler", frame=frame, group=bone)
    if location is not None:
        pb.location = location
        pb.keyframe_insert(data_path="location", frame=frame, group=bone)
    if scale is not None:
        pb.scale = scale
        pb.keyframe_insert(data_path="scale", frame=frame, group=bone)

def key_obj(obj, frame, location=None, scale=None, rotation=None):
    if location is not None:
        obj.location = location
        obj.keyframe_insert(data_path="location", frame=frame)
    if scale is not None:
        obj.scale = scale
        obj.keyframe_insert(data_path="scale", frame=frame)
    if rotation is not None:
        obj.rotation_euler = rotation
        obj.keyframe_insert(data_path="rotation_euler", frame=frame)

def animate_actor(actor, arm, face_parts, width, height):
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end, scene.render.fps = 1, FRAME_END, FPS
    face = ACTORS[actor]["face"]
    wave_bone = ACTORS[actor]["acting"]["wave"]
    tilt = math.radians(ACTORS[actor]["acting"]["head_tilt"])
    # Idle -> attentive/curious -> startled -> warm recovery. A complete four-second
    # acting beat, with blinks, gaze shifts, brow changes, jaw shapes and body response.
    for frame, head_angle, spine_angle, wave_angle in [
        (1,0,0,0),(12,math.radians(1.5),math.radians(0.8),0),
        (24,0,0,0),(30,tilt,math.radians(-1.5),math.radians(-6)),
        (42,tilt,math.radians(-1.5),math.radians(-10)),
        (48,0,0,0),(54,math.radians(-tilt*0.7),math.radians(2),math.radians(-24)),
        (66,math.radians(-tilt*0.7),math.radians(2),math.radians(-18)),
        (72,0,0,0),(84,math.radians(tilt*0.4),math.radians(-0.5),math.radians(5)),
        (96,0,0,0)
    ]:
        key_pose(arm, frame, "head", rotation=(0,head_angle,0))
        key_pose(arm, frame, "spine", rotation=(0,spine_angle,0))
        key_pose(arm, frame, wave_bone, rotation=(0,wave_angle,0))
        # Counter-swing limbs make the body beat read as an intentional gesture.
        if "forearm.R" in arm.pose.bones and wave_bone.endswith(".R"):
            key_pose(arm, frame, "forearm.R", rotation=(0,math.radians(7 if frame in (42,54,66) else 0),0))
        if "tail" in arm.pose.bones:
            key_pose(arm, frame, "tail", rotation=(0,math.radians(5 if frame in (30,42) else -4 if frame in (54,66) else 0),0))

    # Natural blink at rest and at the surprised reaction.
    for lid in face_parts["lids"]:
        for frame, amount in [(1,0.001),(12,0.001),(14,1.0),(17,0.001),(46,0.001),
                              (49,1.0),(52,0.001),(96,0.001)]:
            key_obj(lid, frame, scale=(1,1,amount))
    # Eye direction is animated independently of the face mask.
    for iris in face_parts["irises"]:
        base = iris.location.copy()
        for frame, dx in [(1,0),(24,0),(30,-0.010*width),(42,-0.012*width),
                          (48,0),(54,0.008*width),(66,0.008*width),(72,0),(96,0)]:
            key_obj(iris, frame, location=(base.x+dx,base.y,base.z))
    for brow in face_parts["brows"]:
        for frame, angle in [(1,0),(24,0),(30,0.10),(42,0.13),(48,0),
                             (54,-0.16),(66,-0.13),(72,0),(96,0)]:
            key_obj(brow, frame, rotation=(0,angle,0))
    mouth = face_parts["mouth"]
    for frame, amount in [(1,0.32),(24,0.32),(30,0.42),(42,0.38),
                          (48,0.32),(54,1.05),(66,0.85),(72,0.32),
                          (84,0.45),(96,0.32)]:
        key_obj(mouth, frame, scale=(1,1,amount))
    for obj, values in [
        (face_parts["tongue"], [(1,0.001),(48,0.001),(54,0.8),(66,0.7),(72,0.001),(96,0.001)]),
        (face_parts["teeth"], [(1,0.001),(48,0.001),(54,0.8),(66,0.8),(72,0.001),(96,0.001)])
    ]:
        for frame, amount in values:
            key_obj(obj, frame, scale=(1,1,amount))
    # Blender keyframes default to Bezier interpolation; avoid removed Action.fcurves API in Blender 5.

def setup_camera(width, height):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {
        e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items
    } else "BLENDER_EEVEE"
    scene.render.resolution_x = 400
    scene.render.resolution_y = 400
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = False
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.055,0.075,0.095,1)
    bg.inputs["Strength"].default_value = 0.8
    bpy.ops.object.camera_add(location=(0,-8,0))
    cam = bpy.context.object
    cam.name = "Actor_Test_Camera"
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = max(2.55, width*1.24)
    cam.rotation_euler = (math.radians(90),0,0)
    scene.camera = cam
    bpy.ops.object.light_add(type="AREA", location=(-2,-4,3))
    light = bpy.context.object
    light.data.energy = 500
    light.data.shape = "DISK"
    light.data.size = 5
    light.rotation_euler = (math.radians(25),0,math.radians(-15))

def build_actor(actor):
    reset_scene()
    cfg = ACTORS[actor]
    image_path = PREPARED / cfg["era"] / cfg["file"]
    if not image_path.is_file():
        raise FileNotFoundError("Missing original prepared character art: " + str(image_path))
    img = bpy.data.images.load(str(image_path), check_existing=False)
    img.pack()
    iw, ih = [int(x) for x in img.size]
    width, height = 2.0*iw/ih, 2.0
    mesh = make_plane_mesh(img, width, height)
    mat = bpy.data.materials.new(actor + "_Original_Artwork")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = img
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"
    elif hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    mesh.materials.append(mat)
    puppet = bpy.data.objects.new(actor + "_ORIGINAL_ARTWORK", mesh)
    bpy.context.collection.objects.link(puppet)
    arm, specs = make_armature(actor, width, height)
    assign_weights(mesh, puppet, specs, width, height)
    mod = puppet.modifiers.new(actor + "_Skeletal_Deformation", "ARMATURE")
    mod.object = arm
    puppet.parent = arm
    face_parts = build_face(actor, arm, width, height)
    animate_actor(actor, arm, face_parts, width, height)
    setup_camera(width, height)

    out_dir = OUT / actor
    out_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    # Checkpoint the editable rig BEFORE rendering any preview frames. If rendering
    # is interrupted, the character project is still preserved on disk.
    rig_path = out_dir / (actor + "_actor_rig.blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(rig_path))
    (out_dir / "rig-checkpoint.json").write_text(json.dumps({
        "actor": actor, "rig_saved": True, "source": str(image_path.relative_to(ROOT))
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    # Only 24 pose samples per character; FFmpeg creates a standard 24-fps preview.
    for frame in range(1, FRAME_END + 1, 4):
        scene.frame_set(frame)
        scene.render.filepath = str(out_dir / f"frame_{(frame + 3) // 4:04d}.png")
        bpy.ops.render.render(write_still=True)

    report = {
        "actor": actor, "display_name": cfg["display"],
        "source": str(image_path.relative_to(ROOT)),
        "source_dimensions": [iw, ih],
        "mesh_vertices": len(mesh.vertices), "mesh_faces": len(mesh.polygons),
        "body_bones": [b[0] for b in specs],
        "face_controls": ["face_eye.L","face_eye.R","face_brow.L","face_brow.R","face_jaw","face_gaze"],
        "face_parts": len(face_parts["eyes"])*5 + len(face_parts["brows"]) + 4,
        "animation": {"fps": FPS, "frames": FRAME_END, "seconds": FRAME_END/FPS,
                      "beats": ["idle_blink","curious_gaze","surprise_reaction","warm_recovery"]},
        "validation": "source artwork retained; skeletal body mesh and face overlay controls generated; visual review required"
    }
    (out_dir / "validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ACTOR_RIG_BUILT", json.dumps(report, ensure_ascii=False))
    return report

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    reports = []
    requested = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    actors = requested or ["fyodor","matroskin","sharik","pechkin","fyodor_modern","matroskin_modern","sharik_modern","pechkin_modern"]
    unknown = set(actors) - set(ACTORS)
    if unknown:
        raise SystemExit("Unknown actor(s): " + ", ".join(sorted(unknown)))
    for actor in actors:
        reports.append(build_actor(actor))
    # Each actor is built in a separate Blender process by GitHub Actions.
    # Rebuild the manifest from every completed validation report instead of
    # overwriting it with only the actor from the last process.
    all_reports = []
    for report_path in sorted(OUT.glob("*/validation.json")):
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemExit(f"Invalid actor validation report {report_path}: {exc}")
        if report.get("actor") != report_path.parent.name:
            raise SystemExit(f"Actor/report path mismatch: {report_path}")
        all_reports.append(report)

    expected = list(ACTORS)
    found = {report["actor"] for report in all_reports}
    missing = [actor for actor in expected if actor not in found]
    summary = {
        "actors": all_reports,
        "status": "generated" if not missing else "partial",
        "expected_actors": expected,
        "missing_actors": missing,
        "last_build_requested": actors,
        "note": (
            "Current artwork is a single textured mesh with skeletal deformation; "
            "independent limb cutout layers are not yet present. Visual review and "
            "layer-separation work are required before production use."
        ),
    }
    (OUT / "actor-rig-manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8"
    )
    print("ACTOR_RIG_MANIFEST", len(all_reports), "of", len(expected), "actors; missing:", missing)

if __name__ == "__main__":
    main()
