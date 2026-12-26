#!/usr/bin/env python3
"""Extract the original packed character artwork from legacy holiday Blender files.

Only packed image datablocks are considered. No render, repaint, recolour or regeneration
is performed. The exported PNG is validated for RGBA transparency by the CI workflow.
"""
import json
import sys
from pathlib import Path
import bpy

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "production/assets/characters/prepared/holiday"
SOURCES = {
    "ded_moroz": ROOT / "production/actor-rigs/ded_moroz/ded_moroz_actor_rig.blend",
    "snegurochka": ROOT / "production/actor-rigs/snegurochka/snegurochka_actor_rig.blend",
}

def extract(actor, blend_path):
    if not blend_path.is_file():
        raise FileNotFoundError(f"{actor}: legacy blend not found: {blend_path}")
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    candidates = []
    for image in bpy.data.images:
        packed = getattr(image, "packed_file", None)
        width, height = (int(image.size[0]), int(image.size[1]))
        if packed is not None and width >= 128 and height >= 128 and image.channels >= 4 and image.has_data:
            candidates.append(image)
    if not candidates:
        raise RuntimeError(f"{actor}: no packed artwork image of at least 128x128 found")
    candidates.sort(key=lambda img: (int(img.size[0]) * int(img.size[1]), img.name), reverse=True)
    selected = candidates[0]
    width, height = int(selected.size[0]), int(selected.size[1])
    if width * height < 40000:
        raise RuntimeError(f"{actor}: selected packed image is too small: {width}x{height}")
    DEST.mkdir(parents=True, exist_ok=True)
    target = DEST / (actor.replace("_", "-") + ".png")
    selected.filepath_raw = str(target)
    selected.file_format = "PNG"
    selected.save()
    if not target.is_file() or target.stat().st_size < 10000:
        raise RuntimeError(f"{actor}: PNG export failed or produced a tiny file")
    report = {
        "actor": actor,
        "source_blend": str(blend_path.relative_to(ROOT)),
        "packed_image_name": selected.name,
        "canvas_px": [width, height],
        "packed_image_candidates": [
            {"name": img.name, "size_px": [int(img.size[0]), int(img.size[1])]}
            for img in candidates
        ],
        "output": str(target.relative_to(ROOT)),
        "output_bytes": target.stat().st_size,
        "method": "packed_image.save()",
        "repainted": False
    }
    print("HOLIDAY_TEXTURE_EXTRACTED", json.dumps(report, ensure_ascii=False))
    return report

def main():
    reports = [extract(actor, path) for actor, path in SOURCES.items()]
    (DEST / "extraction-report.json").write_text(
        json.dumps({"extractions": reports}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )

if __name__ == "__main__":
    main()
