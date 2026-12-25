#!/usr/bin/env python3
"""Build every configured character rig in one Blender CI invocation.

Incomplete templates are recorded as BLOCKED, never converted into fake rigs.
Each ready actor is saved as production/actor-rigs/<actor>/<actor>_cutout_rig.blend.
"""
import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_cutout_rig as builder

ACTORS = (
    "fyodor", "matroskin", "sharik", "pechkin",
    "fyodor_modern", "matroskin_modern", "sharik_modern", "pechkin_modern",
    "kurochkin", "ded_moroz", "snegurochka",
)

def main():
    report = []
    for actor in ACTORS:
        config_path = builder.RIG_ROOT / actor / "rig.json"
        if not config_path.is_file():
            report.append({"actor": actor, "status": "BLOCKED", "reason": "missing rig.json/source registration"})
            print("BATCH_BLOCKED", actor, "missing rig.json")
            continue
        try:
            cfg = json.loads(config_path.read_text(encoding="utf-8"))
            parts_dir = builder.RIG_ROOT / actor / "parts"
            if not cfg.get("bones") or not cfg.get("parts"):
                raise ValueError("rig template has no measured bones and/or segmented sprite parts")
            if not (parts_dir / "manifest.json").is_file():
                raise ValueError("parts/manifest.json is missing")
            if not (parts_dir / "face_variants").is_dir():
                raise ValueError("face variant overlays (eyes/brows/mouth) are missing")
            result = builder.build(actor)
            report.append({
                "actor": actor,
                "status": "BUILT",
                "blend_file": result["blend_file"],
                "bone_count": result["bone_count"],
                "part_count": len(result["parts"]),
                "face_variant_layers": result["face_variant_layers"],
                "face_controls": result["face_controls"],
            })
            print("BATCH_BUILT", actor, result["blend_file"])
        except (ValueError, SystemExit) as exc:
            report.append({"actor": actor, "status": "BLOCKED", "reason": str(exc)})
            print("BATCH_BLOCKED", actor, str(exc))
        except Exception as exc:
            report.append({"actor": actor, "status": "FAILED", "reason": repr(exc), "traceback": traceback.format_exc()})
            print("BATCH_FAILED", actor, repr(exc))
    out = ROOT / "production/actor-rigs"
    out.mkdir(parents=True, exist_ok=True)
    target = out / "batch-build-report.json"
    target.write_text(json.dumps({"actors": report, "built": sum(x["status"] == "BUILT" for x in report),
                                  "blocked": sum(x["status"] == "BLOCKED" for x in report),
                                  "failed": sum(x["status"] == "FAILED" for x in report)}, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    print("BATCH_REPORT", target)
    if any(x["status"] == "FAILED" for x in report):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
