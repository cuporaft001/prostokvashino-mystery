#!/usr/bin/env python3
"""Extract the original packed character artwork from legacy holiday Blender files.

Only packed image datablocks are considered. No render, repaint, recolour or regeneration
is performed. The exported PNG is validated for RGBA transparency by the CI workflow.
"""
import json
import sys
from pathlib import Path
import bpy
import cv2
import numpy as np
from PIL import Image, ImageFilter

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
    # Preserve a genuine packed alpha channel when it already contains a cutout.
    # The old RGB flood fill destroyed Snegurochka: her source has an alpha mask,
    # while the transparent canvas RGB values resemble the neutral character details.
    rgba = Image.open(target).convert("RGBA")
    rgba_pixels = np.asarray(rgba, dtype=np.uint8)
    rgb = rgba_pixels[:, :, :3].copy()
    source_alpha = rgba_pixels[:, :, 3].copy()
    h, w = rgb.shape[:2]
    total_pixels = h * w
    source_transparent = int(np.count_nonzero(source_alpha < 255))
    source_opaque = int(np.count_nonzero(source_alpha == 255))
    has_existing_cutout = (
        int(source_alpha.min()) == 0
        and source_transparent >= max(1000, int(total_pixels * 0.01))
        and source_opaque >= 1000
    )

    if has_existing_cutout:
        # Keep source edge antialiasing exactly; do not key transparent RGB pixels.
        alpha = Image.fromarray(source_alpha, "L")
        method = "preserved_packed_RGBA_alpha"
        background_ratio = source_transparent / total_pixels
    else:
        # Conservative corner-connected colour key for genuinely opaque artwork.
        regions = []
        for x, y in ((0, 0), (w-1, 0), (0, h-1), (w-1, h-1)):
            seed = tuple(int(v) for v in rgb[y, x])
            if max(seed) - min(seed) > 90:
                continue
            mask = np.zeros((h+2, w+2), dtype=np.uint8)
            cv2.floodFill(rgb.copy(), mask, (x, y), (0, 0, 0),
                          loDiff=(25, 25, 25), upDiff=(25, 25, 25),
                          flags=4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8))
            regions.append(mask[1:-1, 1:-1] > 0)
        if not regions:
            raise RuntimeError(f"{actor}: no neutral corner background seed; refusing colour key")
        background = np.logical_or.reduce(regions)
        background_ratio = float(np.count_nonzero(background)) / total_pixels
        # Never accept a key that consumes virtually the entire character canvas.
        if background_ratio > 0.95:
            raise RuntimeError(
                f"{actor}: refusing destructive flood fill; background mask covers "
                f"{background_ratio:.2%} of the canvas"
            )
        alpha = Image.fromarray(np.where(background, 0, 255).astype(np.uint8), "L")
        alpha = alpha.filter(ImageFilter.GaussianBlur(radius=1.0))
        method = "corner_connected_RGB_flood_fill"

    keyed = Image.fromarray(np.dstack((rgb, np.asarray(alpha))), "RGBA")
    keyed.save(target, optimize=True)
    alpha_range = keyed.getchannel("A").getextrema()
    alpha_values = np.asarray(keyed.getchannel("A"), dtype=np.uint8)
    transparent_pixels = int(np.count_nonzero(alpha_values < 255))
    opaque_pixels = int(np.count_nonzero(alpha_values == 255))
    if alpha_range != (0, 255) or transparent_pixels < 100 or opaque_pixels < 1000:
        raise RuntimeError(
            f"{actor}: unusable output alpha {alpha_range}; "
            f"transparent={transparent_pixels}, opaque={opaque_pixels}"
        )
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
        "method": "packed_image.save() + " + method,
        "source_alpha_extrema": list(Image.open(target).getchannel("A").getextrema()) if method == "preserved_packed_RGBA_alpha" else [255, 255],
        "background_tolerance": 25 if method == "corner_connected_RGB_flood_fill" else None,
        "background_or_source_transparency_ratio": background_ratio,
        "edge_feather_px": 1.0 if method == "corner_connected_RGB_flood_fill" else "preserved",
        "alpha_extrema": list(alpha_range),
        "transparent_pixels": transparent_pixels,
        "opaque_pixels": opaque_pixels,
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
