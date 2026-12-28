#!/usr/bin/env python3
"""Quality-gate and integrate Package 2-3 cutout rigs into production actor folders."""
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "production/assets/characters/rigging/previews/package23"
ACTOR_ROOT = ROOT / "production/actor-rigs"
MANIFEST = ACTOR_ROOT / "actor-rig-manifest.json"

# Package IDs -> canonical actor directory IDs already used by the production project.
ACTOR_MAP = {
    "soviet_sharik": "sharik",
    "modern_sharik": "sharik_modern",
    "modern_matroskin": "matroskin_modern",
    "modern_pechkin": "pechkin_modern",
    "kurochkin": "kurochkin",
    "soviet_pechkin": "pechkin",
    "ded_moroz": "ded_moroz",
    "snegurochka": "snegurochka",
}
FACE_VARIANTS = {
    "eyes": ["open", "closed", "look_left", "look_up", "look_right", "look_down", "happy", "wide", "squint", "worried"],
    "brows": ["neutral", "up", "frown", "sad", "inner_up"],
    "mouth": ["original", "closed", "smile", "open", "talk", "frown", "round", "grin"],
}
EXPECTED = list(ACTOR_MAP)


def fail(message):
    raise SystemExit("PACKAGE23_INTEGRATION_ERROR: " + message)


def changed_ratio(a_path, b_path, roi=None):
    a = Image.open(a_path).convert("RGB")
    b = Image.open(b_path).convert("RGB")
    if a.size != b.size:
        fail(f"Render dimensions differ: {a_path.name} vs {b_path.name}")
    if roi is not None:
        a = a.crop(roi)
        b = b.crop(roi)
    aa, bb = np.asarray(a).astype(np.int16), np.asarray(b).astype(np.int16)
    d = np.abs(aa - bb)
    return float(np.any(d > 12, axis=2).mean()), float(d.mean())


def face_roi(image_path, canvas, bbox):
    # Same camera/framing compensation used by package23_build.sheets().
    w, h = canvas
    x0, y0, x1, y1 = bbox
    with Image.open(image_path) as im:
        scale = im.width / (w * 1.3)
        box = (
            max(0, int((x0 + 0.15 * w) * scale)),
            max(0, int((y0 + 0.15 * h) * scale)),
            min(im.width, int((x1 + 0.15 * w) * scale)),
            min(im.height, int((y1 + 0.15 * h) * scale)),
        )
    if box[2] <= box[0] or box[3] <= box[1]:
        fail(f"Invalid face render crop for {image_path}")
    return box


def main():
    for mode in ("segment", "blender"):
        status_path = OUT / f"status-{mode}.json"
        if not status_path.is_file():
            fail(f"Missing {status_path.name}")
        status = json.loads(status_path.read_text())
        bad = {k: v for k, v in status.items() if not str(v).startswith("built")}
        missing = sorted(set(EXPECTED) - set(status))
        if bad or missing:
            fail(f"{mode} status: failures={bad}, missing={missing}")

    manifest = json.loads(MANIFEST.read_text())
    manifest_actors = {a["actor"]: a for a in manifest["actors"]}
    report = {"status": "passed", "actors": []}

    for actor, canonical in ACTOR_MAP.items():
        src = OUT / "rigs" / actor
        cfg_path, check_path = src / "rig.json", src / "blend-check.json"
        blend_path = src / f"{actor}.blend"
        if not all(p.is_file() and p.stat().st_size for p in (cfg_path, check_path, blend_path)):
            fail(f"{actor}: missing rig.json, blend-check.json, or .blend")
        cfg = json.loads(cfg_path.read_text())
        check = json.loads(check_path.read_text())
        if not check.get("reopened") or not check.get("meshes") or not check.get("bones"):
            fail(f"{actor}: Blender reopen/mesh/bone check failed")
        bone_names = {b["name"] for b in cfg.get("bones", [])}
        part_bones = {p["bone"] for p in cfg.get("parts", [])}
        missing_bindings = sorted(part_bones - bone_names)
        if missing_bindings:
            fail(f"{actor}: sprite parts are not bound to bones: {missing_bindings}")
        if len(bone_names) < 5 or len(cfg.get("parts", [])) < 5:
            fail(f"{actor}: suspiciously incomplete skeleton or cutout parts")
        helper_bones = sorted(bone_names - part_bones)
        for group, names in FACE_VARIANTS.items():
            for name in names:
                p = src / "parts" / "face" / group / f"{name}.png"
                if not p.is_file() or p.stat().st_size == 0:
                    fail(f"{actor}: missing face variant {group}/{name}.png")
        renders = src / "renders"
        for name in ("pose_neutral", "pose_head_tilt", "pose_arms_up", "pose_torso_turn",
                     "face_neutral", "face_blink", "face_happy", "face_wide",
                     "face_look_left", "face_look_right", "face_look_down",
                     "face_joy", "face_sad", "face_surprise", "face_fear", "face_curious", "face_laugh",
                     "face_concerned", "face_speaking", "face_look_up", "face_squint", "face_worried"):
            if not (renders / f"{name}.png").is_file():
                fail(f"{actor}: missing required render {name}.png")

        canvas = cfg["canvas"]
        bbox = cfg["faces"]["head_bbox"]
        roi = face_roi(renders / "face_neutral.png", canvas, bbox)
        face_metrics = {}
        for name in ("blink", "joy", "sad", "surprise"):
            ratio, mae = changed_ratio(renders / "face_neutral.png",
                                       renders / f"face_{name}.png", roi)
            face_metrics[f"neutral_vs_{name}"] = {"changed_ratio": round(ratio, 5), "mae": round(mae, 3)}
            minimum = {"blink": 0.008, "joy": 0.015, "sad": 0.015, "surprise": 0.020}[name]
            if ratio < minimum:
                fail(f"{actor}: {name} expression is too weak ({ratio:.5%} < {minimum:.2%})")
        gaze_ratio, gaze_mae = changed_ratio(renders / "face_look_left.png",
                                             renders / "face_look_right.png", roi)
        face_metrics["look_left_vs_right"] = {
            "changed_ratio": round(gaze_ratio, 5), "mae": round(gaze_mae, 3)
        }
        if gaze_ratio < 0.002:
            fail(f"{actor}: left/right gaze variants are too weak ({gaze_ratio:.5%})")
        down_ratio, down_mae = changed_ratio(renders / "face_neutral.png",
                                             renders / "face_look_down.png", roi)
        face_metrics["neutral_vs_look_down"] = {
            "changed_ratio": round(down_ratio, 5), "mae": round(down_mae, 3)
        }
        if down_ratio < 0.002:
            fail(f"{actor}: downward gaze is too weak ({down_ratio:.5%})")

        for name, threshold in (("happy", 0.003), ("wide", 0.005), ("squint", 0.004), ("worried", 0.004)):
            ratio, mae = changed_ratio(renders / "face_neutral.png",
                                       renders / f"face_{name}.png", roi)
            face_metrics[f"neutral_vs_{name}_eyes"] = {
                "changed_ratio": round(ratio, 5), "mae": round(mae, 3)
            }
            if ratio < threshold:
                fail(f"{actor}: {name} eye shape is too weak ({ratio:.5%} < {threshold:.2%})")

        for expression, threshold in (("fear", 0.004), ("curious", 0.004), ("laugh", 0.004),
                                      ("concerned", 0.004), ("speaking", 0.003)):
            ratio, mae = changed_ratio(renders / "face_neutral.png",
                                       renders / f"face_{expression}.png", roi)
            face_metrics[f"neutral_vs_{expression}"] = {
                "changed_ratio": round(ratio, 5), "mae": round(mae, 3)
            }
            if ratio < threshold:
                fail(f"{actor}: {expression} expression is too weak ({ratio:.5%} < {threshold:.2%})")

        pose_metrics = {}
        for name in ("head_tilt", "arms_up", "torso_turn"):
            ratio, mae = changed_ratio(renders / "pose_neutral.png",
                                       renders / f"pose_{name}.png")
            pose_metrics[f"neutral_vs_{name}"] = {"changed_ratio": round(ratio, 5), "mae": round(mae, 3)}
            if ratio < 0.003:
                fail(f"{actor}: {name} pose is visually indistinguishable from neutral ({ratio:.5%})")
        for optional in ("legs_bent", "tail", "bicycle", "neck_tilt"):
            p = renders / f"pose_{optional}.png"
            if p.is_file():
                ratio, mae = changed_ratio(renders / "pose_neutral.png", p)
                pose_metrics[f"neutral_vs_{optional}"] = {
                    "changed_ratio": round(ratio, 5), "mae": round(mae, 3)
                }

        if {"thigh.L", "thigh.R", "shin.L", "shin.R"}.issubset(bone_names):
            leg_pose = renders / "pose_legs_bent.png"
            if not leg_pose.is_file():
                fail(f"{actor}: missing legs_bent render for full-body rig")
            ratio, mae = changed_ratio(renders / "pose_neutral.png", leg_pose)
            pose_metrics["neutral_vs_legs_bent"] = {
                "changed_ratio": round(ratio, 5), "mae": round(mae, 3)
            }
            if ratio < 0.006:
                fail(f"{actor}: leg bend is too weak ({ratio:.5%} < 0.60%)")

        target_folder = ACTOR_ROOT / canonical / "package23_cutout"
        if not (ACTOR_ROOT / canonical).is_dir():
            fail(f"Missing canonical production actor folder: {canonical}")
        target_folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(blend_path, target_folder / "rig.blend")
        shutil.copy2(cfg_path, target_folder / "rig.json")
        shutil.copy2(check_path, target_folder / "blend-check.json")
        shutil.copy2(src / "map.jpg", target_folder / "map.jpg")
        shutil.copytree(src / "parts", target_folder / "parts", dirs_exist_ok=True)
        shutil.copytree(renders, target_folder / "renders", dirs_exist_ok=True)

        actor_entry = manifest_actors.get(canonical)
        if actor_entry is None:
            fail(f"{canonical} is absent from actor-rig-manifest.json")
        actor_entry["package23_cutout"] = {
            "blend_file": str((target_folder / "rig.blend").relative_to(ROOT)),
            "rig_json": str((target_folder / "rig.json").relative_to(ROOT)),
            "version": "package23",
            "bone_count": len(cfg["bones"]),
            "part_count": len(cfg["parts"]),
            "helper_bones": helper_bones,
            "face_variants": {k: len(v) for k, v in FACE_VARIANTS.items()},
            "visual_qa": "passed",
        }
        report["actors"].append({
            "package_actor": actor,
            "production_actor": canonical,
            "bone_count": len(cfg["bones"]),
            "part_count": len(cfg["parts"]),
            "helper_bones": helper_bones,
            "face_metrics": face_metrics,
            "pose_metrics": pose_metrics,
            "integrated_folder": str((target_folder).relative_to(ROOT)),
        })

    manifest["status"] = "generated_with_package23_cutout_integration"
    manifest["missing_actors"] = []
    manifest["note"] = (
        "Package 2-3 cutout rigs are integrated as versioned package23_cutout assets for the eight listed actors. "
        "The prior actor rig files are preserved. package23_cutout visual QA checks generated expression and pose "
        "renders; final artistic acceptance of seams and extreme deformations remains a manual review."
    )
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    (ACTOR_ROOT / "package23-cutout-qa.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps({"status": report["status"], "integrated": len(report["actors"]),
                      "actors": [x["production_actor"] for x in report["actors"]]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
