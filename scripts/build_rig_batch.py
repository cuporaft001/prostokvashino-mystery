#!/usr/bin/env python3
"""Build a selected batch of true cut-out character rigs in one Blender process."""
import argparse
import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_cutout_rig as builder

ALL_ACTORS = (
    "fyodor", "matroskin", "sharik", "pechkin",
    "fyodor_modern", "matroskin_modern", "sharik_modern", "pechkin_modern",
    "kurochkin", "ded_moroz", "snegurochka",
)
PACKAGE1 = ("fyodor", "matroskin", "fyodor_modern")
FACE_REQUIREMENTS = {
    "eyes": ("open", "blink", "laugh", "sad"),
    "brows": ("neutral", "joy", "surprise", "sad"),
    "mouth": ("closed", "open_a", "open_o", "smile", "sad"),
}

def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--actors", nargs="+", choices=ALL_ACTORS, default=None)
    parser.add_argument("--require-built", action="store_true",
                        help="fail unless every requested actor produces a validated cutout rig")
    return parser.parse_args(argv)

def main():
    args = parse_args()
    actors = args.actors or ALL_ACTORS
    report = []
    for actor in actors:
        config_path = builder.RIG_ROOT / actor / "rig.json"
        try:
            if not config_path.is_file():
                raise ValueError("missing rig.json")
            cfg = json.loads(config_path.read_text(encoding="utf-8"))
            parts_dir = builder.RIG_ROOT / actor / "parts"
            parts = cfg.get("parts", [])
            if not cfg.get("bones") or not parts:
                raise ValueError("rig template has no segmented body parts")
            if not any(p.get("name") == "head" for p in parts) or not any(p.get("name") == "torso" for p in parts):
                raise ValueError("head and torso cutout layers are required")
            manifest_path = parts_dir / "manifest.json"
            if not manifest_path.is_file():
                raise ValueError("parts/manifest.json is missing")
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if len(manifest.get("parts", [])) != len(parts):
                raise ValueError("manifest part count does not match rig.json")
            if not (parts_dir / "head_base.png").is_file():
                raise ValueError("flat-filled alpha-preserving head_base.png is missing")
            face_root = parts_dir / "face_variants"
            for group, names in FACE_REQUIREMENTS.items():
                missing = [name for name in names if not (face_root / group / (name + ".png")).is_file()]
                if missing:
                    raise ValueError(f"{group} face variants missing: {missing}")
            # Thighs must remain non-destructive so the pelvis/torso is not punched out.
            for part in parts:
                if part.get("name", "").startswith("thigh_") and part.get("remove_from_torso", False):
                    raise ValueError(f"{part['name']} must keep remove_from_torso=false")
            result = builder.build(actor)
            blend = ROOT / result["blend_file"]
            if not blend.is_file() or blend.stat().st_size < 10000:
                raise ValueError("cutout .blend output is missing or unexpectedly small")
            if not result.get("parts") or len(result.get("face_variant_layers", [])) < 13:
                raise ValueError("cutout build is missing body or facial overlay layers")
            report.append({
                "actor": actor,
                "status": "BUILT",
                "blend_file": result["blend_file"],
                "blend_bytes": blend.stat().st_size,
                "bone_count": result["bone_count"],
                "part_count": len(result["parts"]),
                "face_variant_layers": result["face_variant_layers"],
                "face_controls": result["face_controls"],
            })
            print("BATCH_BUILT", actor, result["blend_file"], "parts", len(result["parts"]),
                  "face_layers", len(result["face_variant_layers"]))
        except (ValueError, SystemExit) as exc:
            report.append({"actor": actor, "status": "BLOCKED", "reason": str(exc)})
            print("BATCH_BLOCKED", actor, str(exc))
        except Exception as exc:
            report.append({"actor": actor, "status": "FAILED", "reason": repr(exc),
                           "traceback": traceback.format_exc()})
            print("BATCH_FAILED", actor, repr(exc))
    out = ROOT / "production/actor-rigs"
    out.mkdir(parents=True, exist_ok=True)
    target = out / "batch-build-report.json"
    data = {"actors": report,
            "built": sum(x["status"] == "BUILT" for x in report),
            "blocked": sum(x["status"] == "BLOCKED" for x in report),
            "failed": sum(x["status"] == "FAILED" for x in report)}
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("BATCH_REPORT", target)
    if data["failed"] or (args.require_built and data["built"] != len(actors)):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
