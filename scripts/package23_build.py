#!/usr/bin/env python3
"""Package 2-3 pipeline. Modes: segment (PIL/cv2), blender (inside bpy), sheets (PIL).
Annotation coordinates are pixels of the 1100px review map; converted to source pixels here."""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANN = ROOT / "production/assets/characters/rigging/package23"
OUT = ROOT / "production/assets/characters/rigging/previews/package23"
WORK = OUT / "rigs"
PREP = ROOT / "production/assets/characters/prepared"
sys.path.insert(0, str(ROOT / "scripts"))
ACTORS = ["soviet_sharik", "modern_sharik", "modern_matroskin", "modern_pechkin",
          "kurochkin", "soviet_pechkin", "ded_moroz", "snegurochka"]
EMOTIONS = {
    "neutral": (0, 0, 0), "joy": (0, 1, 2), "surprise": (7, 1, 3),
    "sad": (5, 3, 5), "annoyed": (0, 2, 5), "fear": (7, 4, 6),
    "curious": (2, 1, 2), "laugh": (8, 1, 7), "concerned": (9, 4, 5),
    "speaking": (0, 0, 4),
}
EMOTION_OVERRIDES = {"ded_moroz": dict(EMOTIONS), "snegurochka": dict(EMOTIONS)}
VARIANTS = {
    "eyes": ["open", "closed", "look_left", "look_up", "look_right", "look_down", "happy", "wide", "squint", "worried"],
    "brows": ["neutral", "up", "frown", "sad", "inner_up"],
    "mouth": ["original", "closed", "smile", "open", "talk", "frown", "round", "grin"],
}


def segment(actor):
    import cv2
    import numpy as np
    from PIL import Image
    from package23_review_maps import SOURCES, crop_box
    ann = json.loads((ANN / f"{actor}.json").read_text())
    src = Image.open(PREP / SOURCES[actor]).convert("RGBA")
    box = crop_box(actor, src)
    rgba = np.array(src.crop(box))
    h, w = rgba.shape[:2]
    k = 1100 / max(w, h)
    pt = lambda p: [p[0] / k, p[1] / k]
    alpha = rgba[:, :, 3]
    fg = alpha > 20
    contour = ann.get("contour", False)
    masks, meta = {}, {}
    for name, parent, pivot, tip, z, shape in ann["parts"]:
        m = np.zeros((h, w), np.uint8)
        if isinstance(shape, dict):
            cx, cy, rx, ry = [int(round(v / k)) for v in shape["wheel"]]
            cv2.ellipse(m, (cx, cy), (rx, ry), 0, 0, 360, 1, -1)
        else:
            polys = shape if isinstance(shape[0][0], list) else [shape]
            for poly in polys:
                cv2.fillPoly(m, [np.array([pt(p) for p in poly], np.int32)], 1)
        masks[name] = (m > 0) & fg
        meta[name] = {"parent": parent, "pivot": pt(pivot), "tip": pt(tip), "z": z}
    union = np.logical_or.reduce(list(masks.values()))
    left = fg & ~union
    left_pct = round(100 * left.sum() / max(1, fg.sum()), 2)
    if not contour and left.any():
        names = list(masks)
        dist = np.stack([cv2.distanceTransform((~masks[n]).astype(np.uint8), cv2.DIST_L2, 3) for n in names])
        owner = dist.argmin(0)
        for i, n in enumerate(names):
            masks[n] |= left & (owner == i)
    # Joint overlap: a child borrows a disc of its parent's pixels around the pivot.
    for n, m in meta.items():
        if m["parent"] in masks:
            disc = np.zeros((h, w), np.uint8)
            cv2.circle(disc, (int(m["pivot"][0]), int(m["pivot"][1])), int(14 / k), 1, -1)
            masks[n] |= (disc > 0) & masks[m["parent"]]
    folder = WORK / actor / "parts"
    folder.mkdir(parents=True, exist_ok=True)
    parts, generated = [], {}
    for name, mask in masks.items():
        if not mask.any():
            raise SystemExit(f"{actor}: empty part {name}")
        layer = rgba.copy()
        full = mask.copy()
        if name in ("torso", "pelvis") and not contour:
            shape = next(p for p in ann["parts"] if p[0] == name)[5]
            poly = np.zeros((h, w), np.uint8)
            cv2.fillPoly(poly, [np.array([pt(p) for p in shape], np.int32)], 1)
            front = np.logical_or.reduce([masks[o] for o in masks if meta[o]["z"] > meta[name]["z"]] or [np.zeros_like(fg)])
            hidden = (poly > 0) & front & fg
            if hidden.any():
                fill = cv2.inpaint(rgba[:, :, :3].copy(), cv2.dilate(hidden.astype(np.uint8), np.ones((3, 3), np.uint8)), 5, cv2.INPAINT_TELEA)
                layer[:, :, :3][hidden] = fill[hidden]
                full |= hidden
                generated[name] = int(hidden.sum())
                Image.fromarray((hidden * 255).astype(np.uint8)).save(folder / f"{name}-generated-mask.png")
        layer[:, :, 3] = np.where(full, alpha, 0)
        ys, xs = np.where(full)
        bbox = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
        Image.fromarray(layer).crop(bbox).save(folder / f"{name}.png", optimize=True)
        parts.append({"name": name, "file": f"{name}.png", "bone": name, "bbox_px": bbox,
                      "pivot_px": meta[name]["pivot"], "depth": -0.004 * meta[name]["z"]})
    bones = [{"name": n, "parent": m["parent"], "head": [m["pivot"][0] / w, m["pivot"][1] / h],
              "tail": [m["tip"][0] / w, m["tip"][1] / h]} for n, m in meta.items()]
    for name, parent, head, tail in ann.get("bones", []):
        bones.append({"name": name, "parent": parent, "head": [head[0] / k / w, head[1] / k / h],
                      "tail": [tail[0] / k / w, tail[1] / k / h]})
    faces = face_layers(actor, ann["face"], rgba, masks["head"], parts, k, folder)
    cfg = {"actor": actor, "canvas": [w, h], "bones": bones, "parts": parts, "faces": faces,
           "limitations": ann.get("limitations", []),
           "checks": {"unassigned_before_nearest_pct": None if contour else left_pct,
                      "mask_type": "hand_contour" if contour else "alpha_and_polygons",
                      "generated_underlay_px": generated}}
    (WORK / actor / "rig.json").write_text(json.dumps(cfg, indent=1))
    # Review: coloured masks over the source plus bones.
    over = rgba[:, :, :3].astype(float) * 0.45
    for i, mask in enumerate(masks.values()):
        colour = cv2.cvtColor(np.uint8([[[(i * 47) % 180, 220, 255]]]), cv2.COLOR_HSV2RGB)[0, 0]
        over[mask] = rgba[:, :, :3][mask] * 0.4 + colour * 0.6
    over = cv2.resize(over.astype(np.uint8), (round(w * k), round(h * k)))
    for b in bones:
        a = (int(b["head"][0] * w * k), int(b["head"][1] * h * k))
        c = (int(b["tail"][0] * w * k), int(b["tail"][1] * h * k))
        cv2.line(over, a, c, (255, 255, 255), 3)
        cv2.circle(over, a, 6, (0, 0, 0), -1)
        cv2.circle(over, a, 4, (255, 255, 0), -1)
    Image.fromarray(over).save(WORK / actor / "map.jpg", quality=85)


def face_layers(actor, face, rgba, head_mask, parts, k, folder):
    """Overlays on the head crop. Moved pupils/brows reuse source pixels; lids and new mouths are drawn (generated)."""
    import cv2
    import numpy as np
    from PIL import Image
    head = next(p for p in parts if p["name"] == "head")
    x0, y0, x1, y1 = head["bbox_px"]
    rgb = rgba[:, :, :3].copy()
    h, w = rgb.shape[:2]
    s = lambda v: int(round(v / k))
    ink = (45, 25, 20)
    thick = max(2, s(4))

    def ellipse(e, grow=0):
        m = np.zeros((h, w), np.uint8)
        cv2.ellipse(m, (s(e[0]), s(e[1])), (s(e[2]) + grow, s(e[3]) + grow), 0, 0, 360, 255, -1)
        return m

    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)

    def ring_colour(e):
        ring = (ellipse(e, 5) > 0) & (ellipse(e, 1) == 0) & head_mask & (rgb.sum(2) > 200)
        # Prefer actual warm skin pixels around the feature. This avoids sampling
        # Santa's white beard/moustache as the fill colour for mouth variants.
        skin = ring & (hsv[:, :, 0] <= 28) & (hsv[:, :, 1] >= 18) & (hsv[:, :, 1] <= 190) & (hsv[:, :, 2] >= 100)
        sample = rgb[skin] if skin.sum() >= 3 else rgb[ring]
        return [int(v) for v in np.median(sample, axis=0)] if len(sample) else [200, 170, 140]

    def save(group, name, image, area):
        layer = np.zeros((h, w, 4), np.uint8)
        keep = (area > 0) & head_mask
        layer[keep, :3] = image[keep]
        layer[keep, 3] = 255
        (folder / "face" / group).mkdir(parents=True, exist_ok=True)
        Image.fromarray(layer[y0:y1, x0:x1]).save(folder / "face" / group / f"{name}.png")

    eyes, pupils = face["eyes"], face["pupils"]
    area = np.maximum.reduce([ellipse(e, 2) for e in eyes])
    save("eyes", "open", rgb, np.zeros_like(area))
    closed = rgb.copy()
    for e in eyes:
        closed[ellipse(e, 2) > 0] = ring_colour(e)
        cv2.ellipse(closed, (s(e[0]), s(e[1])), (s(e[2]), max(2, s(e[3] * 0.35))), 0, 10, 170, ink, thick, cv2.LINE_AA)
    save("eyes", "closed", closed, area)
    for name, (dx, dy) in {"look_left": (-1, 0), "look_up": (0, -1), "look_right": (1, 0), "look_down": (0, 1)}.items():
        image = rgb.copy()
        for e, p in zip(eyes, pupils):
            pm = ellipse([p[0], p[1], p[2], p[2]], 1) & ellipse(e)
            sclera = (ellipse(e) > 0) & (pm == 0) & (rgb.sum(2) > 500)
            white = np.median(rgb[sclera], axis=0) if sclera.any() else [240, 240, 235]
            image[pm > 0] = white
            # Move pupils far enough to read in the final actor shot, while
            # clipping them to the sclera ellipse so they cannot leave the eye.
            shift = np.float32([[1, 0, dx * max(2, s(p[2] * 2.35))], [0, 1, dy * max(2, s(p[2] * 2.0))]])
            moved = cv2.warpAffine(rgb, shift, (w, h))
            mm = cv2.warpAffine(pm, shift, (w, h)) & ellipse(e)
            image[mm > 127] = moved[mm > 127]
        save("eyes", name, image, area)

    # Happy and surprised eye shapes make the emotion presets visibly distinct.
    happy = rgb.copy()
    for e in eyes:
        cx, cy, rx, ry = s(e[0]), s(e[1]), max(3, s(e[2])), max(2, s(e[3]))
        happy[ellipse(e, 2) > 0] = ring_colour(e)
        smile_eye = np.array([
            [cx - rx, cy + int(ry * 0.15)],
            [cx - int(rx * 0.55), cy + int(ry * 0.62)],
            [cx, cy + int(ry * 0.78)],
            [cx + int(rx * 0.55), cy + int(ry * 0.62)],
            [cx + rx, cy + int(ry * 0.15)],
        ], np.int32)
        cv2.polylines(happy, [smile_eye], False, ink, max(2, s(3)), cv2.LINE_AA)
        cv2.line(happy, (cx - rx, cy + int(ry * 0.15)),
                 (cx - rx - max(1, s(2)), cy - int(ry * 0.2)), ink, max(1, s(2)), cv2.LINE_AA)
    save("eyes", "happy", happy, area)
    squint = rgb.copy()
    for e in eyes:
        cx, cy = s(e[0]), s(e[1])
        rx, ry = max(3, s(e[2])), max(2, s(e[3]))
        squint[ellipse(e, 2) > 0] = ring_colour(e)
        cv2.ellipse(squint, (cx, cy + int(ry * .28)), (rx, max(2, int(ry * .42))),
                    0, 8, 172, ink, max(2, s(3)), cv2.LINE_AA)
    save("eyes", "squint", squint, area)

    worried = rgb.copy()
    for e, p in zip(eyes, pupils):
        cx, cy = s(e[0]), s(e[1])
        rx, ry = max(3, s(e[2])), max(3, s(e[3] * 1.14))
        cv2.ellipse(worried, (cx, cy), (rx, ry), 0, 0, 360, (244, 241, 232), -1, cv2.LINE_AA)
        pr = max(2, s(p[2] * .82))
        cv2.ellipse(worried, (s(p[0]), s(p[1] - p[2] * .25)), (pr, pr), 0, 0, 360, (35,31,32), -1, cv2.LINE_AA)
        cv2.ellipse(worried, (cx, cy), (rx, ry), 0, 0, 360, ink, max(1, s(2)), cv2.LINE_AA)
    save("eyes", "worried", worried, area)


    wide = rgb.copy()
    for e, p in zip(eyes, pupils):
        cx, cy = s(e[0]), s(e[1])
        rx, ry = max(3, s(e[2])), max(3, s(e[3] * 1.28))
        sclera = (ellipse(e) > 0) & (rgb.sum(2) > 500)
        white = np.median(rgb[sclera], axis=0) if sclera.any() else np.array([245, 245, 240])
        cv2.ellipse(wide, (cx, cy), (rx, ry), 0, 0, 360,
                    tuple(int(v) for v in white), -1, cv2.LINE_AA)
        cv2.ellipse(wide, (cx, cy), (rx, ry), 0, 0, 360, ink, max(1, s(2)), cv2.LINE_AA)
        pupil_mask = ellipse([p[0], p[1], p[2], p[2]], 1) & ellipse(e)
        dark = rgb[pupil_mask > 0]
        dark = dark[np.max(dark, axis=1) < 150] if len(dark) else dark
        pupil_colour = np.median(dark, axis=0) if len(dark) else np.array([35, 35, 40])
        pr = max(2, s(p[2] * 0.9))
        px, py = s(p[0]), s(p[1])
        cv2.ellipse(wide, (px, py), (pr, pr), 0, 0, 360,
                    tuple(int(v) for v in pupil_colour), -1, cv2.LINE_AA)
        cv2.circle(wide, (px - max(1, pr // 3), py - max(1, pr // 3)),
                   max(1, pr // 4), (255, 255, 255), -1, cv2.LINE_AA)
    save("eyes", "wide", wide, area)

    brows = face["brows"]
    brow_area = np.zeros((h, w), np.uint8)
    for e in brows:
        brow_area = np.maximum(brow_area, ellipse(e, 2))
    wipe = cv2.dilate(brow_area, np.ones((3, 3), np.uint8))
    base = cv2.inpaint(rgb, wipe, 5, cv2.INPAINT_TELEA)
    mid = np.mean([e[0] for e in brows])
    save("brows", "neutral", rgb, np.zeros_like(wipe))
    brow_styles = {
        "up": (-0.55, -1.35, -0.55),
        "frown": (-0.12, 0.78, 0.30),
        "sad": (0.72, -0.62, -0.48),
        "inner_up": (0.18, -1.55, -0.88),
    }
    for name, (outer_delta, inner_delta, arch_delta) in brow_styles.items():
        image, area = base.copy(), wipe.copy()
        for e in brows:
            cx, cy, rx, ry = s(e[0]), s(e[1]), max(3, s(e[2])), max(2, s(e[3]))
            side = -1 if e[0] < mid else 1
            outer = (cx - rx * 0.78, cy + ry * outer_delta)
            inner = (cx + rx * 0.78, cy + ry * inner_delta)
            if side > 0:
                outer, inner = (cx + rx * 0.78, cy + ry * outer_delta), (cx - rx * 0.78, cy + ry * inner_delta)
            apex = (cx, cy + ry * arch_delta)
            points = np.array([[round(outer[0]), round(outer[1])],
                               [round(apex[0]), round(apex[1])],
                               [round(inner[0]), round(inner[1])]], np.int32)
            cv2.polylines(image, [points], False, ink, max(2, s(3)), cv2.LINE_AA)
            area = np.maximum(area, ellipse(e, 2))
        save("brows", name, image, area)

    e = face["mouth"]
    area = ellipse(e, max(2, s(2)))
    skin = ring_colour(e)
    blank = rgb.copy()
    blank[area > 0] = skin
    cx, cy, rx, ry = s(e[0]), s(e[1]), s(e[2]), s(e[3])
    save("mouth", "original", rgb, np.zeros_like(area))
    for name in ("closed", "smile", "open", "talk", "frown", "round", "grin"):
        image = blank.copy()
        if name == "closed":
            cv2.line(image, (cx-int(rx*.62),cy), (cx+int(rx*.62),cy), ink, thick, cv2.LINE_AA)
        elif name in ("smile","frown"):
            start,end=(8,172) if name=="smile" else (188,352)
            arc_y=cy-ry//4 if name=="smile" else cy+ry//4
            cv2.ellipse(image,(cx,arc_y),(max(3,int(rx*.88)),max(2,int(ry*.82))),
                        0,start,end,ink,max(thick,s(3)),cv2.LINE_AA)
        elif name=="round":
            rr=(max(3,int(rx*.34)),max(3,int(ry*1.05)))
            cv2.ellipse(image,(cx,cy),rr,0,0,360,(74,12,18),-1,cv2.LINE_AA)
            cv2.ellipse(image,(cx,cy),rr,0,0,360,ink,max(1,s(2)),cv2.LINE_AA)
        else:
            wf=.82 if name=="grin" else (.72 if name=="talk" else .54)
            hf=.62 if name=="grin" else (.92 if name=="talk" else .82)
            rr=(max(3,int(rx*wf)),max(3,int(ry*hf)))
            cv2.ellipse(image,(cx,cy),rr,0,0,360,(78,12,20),-1,cv2.LINE_AA)
            if name in ("grin","talk"):
                cv2.ellipse(image,(cx,cy-int(ry*.28)),(max(2,int(rx*wf*.7)),max(2,int(ry*.18))),
                            0,180,360,(224,215,198),-1,cv2.LINE_AA)
            cv2.ellipse(image,(cx,cy),rr,0,0,360,ink,max(1,s(2)),cv2.LINE_AA)
        save("mouth",name,image,area)
    return {"head_bbox": head["bbox_px"], "depth": head["depth"] - 0.001,
            "generated": ["eyes/closed", "eyes/happy", "eyes/wide", "sclera under moved pupils", "skin under moved brows", "mouth/closed", "mouth/smile", "mouth/open"],
            "from_source_pixels": ["pupils", "brow strokes", "mouth/original", "mouth/talk"]}


POSES = {
    "neutral": {},
    "head_tilt": {"head": 0.22},
    "neck_tilt": {"neck": -0.18},
    "arms_out": {"upper_arm.L": 0.35, "upper_arm.R": -0.35},
    "arms_up": {"upper_arm.L": 0.9, "forearm.L": 0.4, "upper_arm.R": -0.9, "forearm.R": -0.4},
    "torso_turn": {"torso": 0.1, "head": -0.12},
    "legs_bent": {"thigh.L": 0.72, "shin.L": -1.05, "thigh.R": -0.72, "shin.R": 1.05},
    "walk": {"thigh.L": -0.62, "shin.L": 0.82, "thigh.R": 0.62, "shin.R": -0.82},
    "crouch": {"thigh.L": 0.95, "shin.L": -1.25, "thigh.R": -0.95, "shin.R": 1.25},
    "tail": {"tail.base": 0.35, "tail.tip": 0.5},
    "prop": {"box": 0.2, "hat": 0.15, "cap": 0.15, "bag": 0.2, "staff": 0.2},
    "bicycle": {"bicycle.front_wheel": 0.5, "bicycle.rear_wheel": 0.5, "bicycle.handlebar": 0.15, "bicycle.crank": 1.0},
}


def blender(actor):
    import bpy
    import build_cutout_rig as base
    base.RIG_ROOT = WORK
    cfg = json.loads((WORK / actor / "rig.json").read_text())
    w, h = cfg["canvas"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scale = 2.0 / h
    arm = base.make_armature(actor, cfg, w, h, scale)
    for part in cfg["parts"]:
        base.make_sprite(actor, part, arm, w, h, scale)
    head = arm.pose.bones["head"]
    emotion_map = EMOTION_OVERRIDES.get(actor, EMOTIONS)
    for prop in ("eyes", "brows", "mouth", "emotion"):
        head[prop] = -1 if prop == "emotion" else 0
        max_value = (len(VARIANTS[prop]) - 1) if prop in VARIANTS else (len(emotion_map) - 1)
        head.id_properties_ui(prop).update(min=-1 if prop == "emotion" else 0, max=max_value)
    head["help"] = "emotion: -1 manual, 0 neutral, 1 joy, 2 surprise, 3 sad, 4 annoyed, 5 fear, 6 curious, 7 laugh, 8 concerned, 9 speaking"
    faces = cfg["faces"]
    # Santa's beard and Snow Maiden's hat/braid otherwise hide valid face layers.
    face_occluders = {
        "ded_moroz": ("hat", "beard"),
        "snegurochka": ("hat", "braid"),
    }
    overlay_depth = faces["depth"]
    occluder_names = face_occluders.get(actor, ())
    occluder_depths = [p["depth"] for p in cfg["parts"] if p["name"] in occluder_names]
    if occluder_depths:
        overlay_depth = min(occluder_depths) - 0.0006
    for slot, group in enumerate(("eyes", "brows", "mouth")):
        for index, name in enumerate(VARIANTS[group]):
            obj = base.make_sprite(actor, {"name": f"face_{group}_{name}", "file": f"face/{group}/{name}.png", "bone": "head",
                                           "bbox_px": faces["head_bbox"], "depth": overlay_depth - slot * 0.0002}, arm, w, h, scale)
            manual = f"(emotion < 0 and {group} != {index})"
            preset = [f"(emotion == {n} and {int(v[slot] != index)} == 1)" for n, v in enumerate(emotion_map.values())]
            for attr in ("hide_render", "hide_viewport"):
                drv = obj.driver_add(attr).driver
                drv.type = "SCRIPTED"
                for var_name in (group, "emotion"):
                    var = drv.variables.new()
                    var.name = var_name
                    var.type = "SINGLE_PROP"
                    var.targets[0].id = arm
                    var.targets[0].data_path = f'pose.bones["head"]["{var_name}"]'
                drv.expression = " or ".join([manual] + preset)
    scene = bpy.context.scene
    engines = {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
    factor = 520 / max(w, h)
    scene.render.resolution_x, scene.render.resolution_y = round(w * factor * 1.3), round(h * factor * 1.3)
    # Review renders are diagnostic, not delivery masters. Keep the source art and
    # saved rig at native resolution; reduce software-Eevee cost for CI previews.
    scene.render.resolution_percentage = 60
    eevee = getattr(scene, "eevee", None)
    if eevee is not None:
        for sample_property in ("taa_render_samples", "taa_samples"):
            if hasattr(eevee, sample_property):
                setattr(eevee, sample_property, 8)
    scene.view_settings.view_transform = "Standard"
    scene.world = bpy.data.worlds.new("bg")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.25, 0.3, 0.35, 1)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = max(w, h) * scale * 1.3
    cam.location = (0, -8, 0)
    cam.rotation_euler = (math.radians(90), 0, 0)
    scene.camera = cam
    renders = WORK / actor / "renders"
    renders.mkdir(exist_ok=True)

    def shot(name, pose, face):
        for pb in arm.pose.bones:
            pb.rotation_euler = (0, 0, pose.get(pb.name, 0.0))
        head["eyes"], head["brows"], head["mouth"], head["emotion"] = face
        arm.update_tag()
        scene.frame_set(scene.frame_current)
        bpy.context.view_layer.update()
        scene.render.filepath = str(renders / f"{name}.png")
        bpy.ops.render.render(write_still=True)

    names = {b["name"] for b in cfg["bones"]}
    tested = []
    for name, pose in POSES.items():
        if pose and not names & set(pose):
            continue
        shot("pose_" + name, pose, (0, 0, 0, -1))
        tested.append(name)
    for number, name in enumerate(emotion_map):
        shot("face_" + name, {}, (0, 0, 0, number))
    for name, face in {"blink": (1, 0, 0, -1), "look_left": (2, 0, 0, -1),
                       "look_right": (4, 0, 0, -1), "look_down": (5, 0, 0, -1),
                       "happy": (6, 0, 0, -1), "wide": (7, 0, 0, -1),
                       "squint": (8, 0, 0, -1), "worried": (9, 0, 0, -1),
                       "look_up": (3, 0, 0, -1), "talk": (0, 0, 4, -1)}.items():
        shot("face_" + name, {}, face)
    for pb in arm.pose.bones:
        pb.rotation_euler = (0, 0, 0)
    head["emotion"] = 0
    blend = WORK / actor / f"{actor}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    assert len(arms) == 1 and len(arms[0].data.bones) == len(cfg["bones"]), "bone count after reopen"
    assert all(o.modifiers and o.vertex_groups for o in meshes), "unbound mesh"
    assert all(i.packed_file for i in bpy.data.images if i.source == "FILE"), "unpacked image"
    (WORK / actor / "blend-check.json").write_text(json.dumps({
        "reopened": True, "bones": [b.name for b in arms[0].data.bones], "meshes": len(meshes),
        "poses_rendered": tested, "blend_bytes": blend.stat().st_size}, indent=1))


def sheets():
    from PIL import Image, ImageDraw
    thumbs = []
    for actor in ACTORS:
        folder = WORK / actor
        files = sorted((folder / "renders").glob("*.png"), key=lambda p: (not p.name.startswith("pose"), p.name != "pose_neutral.png", p.name))
        if not files:
            continue
        cells = [("map", Image.open(folder / "map.jpg"))] + [(f.stem, Image.open(f)) for f in files if f.stem.startswith("pose")]
        faces = [(f.stem, Image.open(f)) for f in files if f.stem.startswith("face")]
        x0, y0, x1, y1 = json.loads((folder / "rig.json").read_text())["faces"]["head_bbox"]
        w, h = json.loads((folder / "rig.json").read_text())["canvas"]
        cropped = []
        for name, im in faces:
            f = im.width / (w * 1.3)
            box = ((x0 + 0.15 * w) * f, (y0 + 0.15 * h) * f, (x1 + 0.15 * w) * f, (y1 + 0.15 * h) * f)
            cropped.append((name, im.crop(tuple(int(v) for v in box))))
        cell = 360
        rows = math.ceil(len(cells) / 4) + math.ceil(len(cropped) / 5)
        top = math.ceil(len(cells) / 4) * cell
        sheet = Image.new("RGB", (1440, top + math.ceil(len(cropped) / 5) * 288), "white")
        for group, cols, size, offset in ((cells, 4, 360, 0), (cropped, 5, 288, top)):
            for i, (name, im) in enumerate(group):
                im = im.convert("RGB")
                k = size / max(im.size)
                im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))))
                x, y = (i % cols) * size, offset + (i // cols) * size
                sheet.paste(im, (x, y))
                ImageDraw.Draw(sheet).text((x + 4, y + 4), name, fill="black", stroke_width=2, stroke_fill="white")
        sheet.save(OUT / f"sheet-{actor}.jpg", quality=82)
        thumbs.append((actor, Image.open(folder / "renders/pose_neutral.png").convert("RGB")))
    table = Image.new("RGB", (1600, 800), "white")
    for i, (name, im) in enumerate(thumbs):
        im.thumbnail((400, 400))
        table.paste(im, ((i % 4) * 400, (i // 4) * 400))
        ImageDraw.Draw(table).text(((i % 4) * 400 + 6, (i // 4) * 400 + 6), name, fill="black", stroke_width=2, stroke_fill="white")
    table.save(OUT / "contact-all.jpg", quality=85)


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    mode = args[0]
    OUT.mkdir(parents=True, exist_ok=True)
    if mode == "sheets":
        sheets()
        return
    status = {}
    for actor in ACTORS:
        if not (ANN / f"{actor}.json").is_file():
            status[actor] = "MISSING annotation"
            continue
        try:
            (segment if mode == "segment" else blender)(actor)
            status[actor] = "built, needs visual review"
        except BaseException as error:
            import traceback
            status[actor] = f"FAILED {error!r} {traceback.format_exc()[-600:]}"
    (OUT / f"status-{mode}.json").write_text(json.dumps(status, indent=1))
    print(json.dumps(status))
    if any(not v.startswith("built") for v in status.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
