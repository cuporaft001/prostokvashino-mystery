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

def detect_checkerboard_cutout(rgb):
    """Recover a silhouette from a two-tone checkerboard flattened into RGB."""
    height, width = rgb.shape[:2]
    rgb_f = rgb.astype(np.float32)

    def reject(stage, **details):
        print("CHECKERBOARD_REJECT", json.dumps({"stage": stage, **details}, ensure_ascii=False))
        return None

    def estimate_period(profile, max_period):
        jumps = np.linalg.norm(np.diff(profile, axis=0), axis=1)
        boundaries = np.where(jumps > 10.0)[0] + 1
        gaps = np.diff(boundaries)
        gaps = gaps[gaps >= 20]
        if len(gaps) < 5:
            return None
        period = float(np.median(gaps))
        if period < 24 or period > max_period / 2:
            return None
        return period

    # These outer strips contain only background on the two holiday source plates.
    bottom_profile = np.median(rgb_f[max(0, height - 8):height, :, :], axis=0)
    left_profile = np.median(rgb_f[:, :min(8, width), :], axis=1)
    tile_w_approx = estimate_period(bottom_profile, width)
    tile_h_approx = estimate_period(left_profile, height)
    if tile_w_approx is None or tile_h_approx is None:
        return reject("period", tile_w=tile_w_approx, tile_h=tile_h_approx)
    if abs(tile_w_approx - tile_h_approx) / max(tile_w_approx, tile_h_approx) > 0.22:
        return reject("non_square_tiles", tile_w=tile_w_approx, tile_h=tile_h_approx)

    # Cluster RGB values from the clean borders into the two checkerboard tones.
    edge_pixels = np.concatenate((bottom_profile, left_profile), axis=0)
    luminance = edge_pixels.mean(axis=1)
    low, high = np.percentile(luminance, [15, 85]).astype(np.float32)
    for _ in range(20):
        labels = np.abs(luminance - low) <= np.abs(luminance - high)
        if not np.any(labels) or np.all(labels):
            return reject("edge_color_clusters", low=float(low), high=float(high))
        next_low = float(np.median(luminance[labels]))
        next_high = float(np.median(luminance[~labels]))
        if abs(next_low - low) < 0.05 and abs(next_high - high) < 0.05:
            low, high = next_low, next_high
            break
        low, high = next_low, next_high
    labels = np.abs(luminance - low) <= np.abs(luminance - high)
    color0 = np.median(edge_pixels[labels], axis=0)
    color1 = np.median(edge_pixels[~labels], axis=0)
    color_delta = float(np.linalg.norm(color0 - color1))
    if color_delta < 12.0:
        return reject("similar_checker_colors", color_delta=color_delta,
                      color0=color0.tolist(), color1=color1.tolist())
    colors = np.stack((color0, color1)).astype(np.float32)

    def fit_axis(profile, approx_period):
        positions = np.arange(len(profile), dtype=np.int32)
        best = None
        centre = int(round(approx_period))
        # Allow for antialiasing and small raster-scale differences in the saved grid.
        for period in range(max(24, centre - 8), centre + 9):
            for phase in range(period):
                cells = np.floor((positions - phase) / period).astype(np.int32)
                for base_parity in (0, 1):
                    class_ids = (cells + base_parity) & 1
                    expected_line = colors[class_ids]
                    score = float(np.mean(np.linalg.norm(profile - expected_line, axis=1)))
                    if best is None or score < best[0]:
                        best = (score, period, phase, base_parity)
        return best

    fit_x = fit_axis(bottom_profile, tile_w_approx)
    fit_y = fit_axis(left_profile, tile_h_approx)
    if fit_x is None or fit_y is None:
        return reject("phase_fit_missing")
    score_x, tile_w_i, phase_x_i, parity_x = fit_x
    score_y, tile_h_i, phase_y_i, parity_y = fit_y

    y_cells = np.floor((np.arange(height) - phase_y_i) / tile_h_i).astype(np.int32)[:, None]
    x_cells = np.floor((np.arange(width) - phase_x_i) / tile_w_i).astype(np.int32)[None, :]
    best_grid = None
    for grid_offset in (0, 1):
        parity = (y_cells + x_cells + grid_offset) & 1
        expected = np.empty_like(rgb_f)
        expected[parity == 0] = color0
        expected[parity == 1] = color1
        distance = np.linalg.norm(rgb_f - expected, axis=2)
        border_distance = np.concatenate((
            distance[max(0, height - 8):height, :].reshape(-1),
            distance[:, :min(8, width)].reshape(-1),
            distance[:, max(0, width - 8):width].reshape(-1),
        ))
        border_match = float(np.mean(border_distance <= 14.0))
        if best_grid is None or border_match > best_grid[0]:
            best_grid = (border_match, grid_offset, expected, distance, border_distance)

    border_match, grid_offset, expected, distance, border_distance = best_grid
    if border_match < 0.82 or score_x > 24.0 or score_y > 24.0:
        return reject("border_validation", tile_px=[tile_w_i, tile_h_i],
                      phase_px=[phase_x_i, phase_y_i], color0=color0.tolist(),
                      color1=color1.tolist(), border_match=border_match,
                      axis_fit_scores=[score_x, score_y], grid_offset=grid_offset,
                      border_p50=float(np.median(border_distance)),
                      border_p90=float(np.percentile(border_distance, 90)))

    foreground_raw = (distance > 14.0).astype(np.uint8) * 255
    foreground_raw_ratio = float(np.mean(foreground_raw > 0))
    # Antialiased checker boundaries form a thin lattice across the whole plate.
    # Remove narrow lines first; broad coloured character regions survive this opening.
    opening_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    foreground_seed = cv2.morphologyEx(
        foreground_raw, cv2.MORPH_OPEN, opening_kernel, iterations=1
    )
    foreground_seed_ratio = float(np.mean(foreground_seed > 0))
    if foreground_seed_ratio < 0.003 or foreground_seed_ratio > 0.65:
        return reject("foreground_seed_ratio", raw_ratio=foreground_raw_ratio,
                      opened_ratio=foreground_seed_ratio, tile_px=[tile_w_i, tile_h_i],
                      phase_px=[phase_x_i, phase_y_i], border_match=border_match)

    close_size = max(7, int(round(min(tile_w_i, tile_h_i) * 0.10)) | 1)
    close_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close_size, close_size))
    connected = cv2.morphologyEx(foreground_seed, cv2.MORPH_CLOSE, close_kernel, iterations=2)
    contours, _ = cv2.findContours(connected, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return reject("no_foreground_contours", foreground_seed_ratio=foreground_seed_ratio)

    main = max(contours, key=cv2.contourArea)
    main_area = float(cv2.contourArea(main))
    bx, by, bw, bh = cv2.boundingRect(main)
    if main_area < height * width * 0.002 or bh < height * 0.20 or bw < width * 0.025:
        return reject("main_contour_too_small", main_area=main_area,
                      bbox=[bx, by, bw, bh], foreground_seed_ratio=foreground_seed_ratio)

    pad = int(round(max(tile_w_i, tile_h_i) * 0.65))
    x0, y0 = max(0, bx - pad), max(0, by - pad)
    x1, y1 = min(width, bx + bw + pad), min(height, by + bh + pad)
    minimum_component = max(100, int(height * width * 0.00002))
    selected = []
    for contour in contours:
        area = float(cv2.contourArea(contour))
        x, y, w, h = cv2.boundingRect(contour)
        near_main = x < x1 and x + w > x0 and y < y1 and y + h > y0
        if near_main and area >= minimum_component:
            selected.append(contour)
    if not selected:
        return reject("no_selected_contours", main_bbox=[bx, by, bw, bh],
                      contour_count=len(contours))

    silhouette = np.zeros((height, width), dtype=np.uint8)
    cv2.drawContours(silhouette, selected, -1, 255, thickness=cv2.FILLED)
    silhouette_pixels = int(np.count_nonzero(silhouette))
    silhouette_ratio = silhouette_pixels / float(height * width)
    if silhouette_ratio < 0.005 or silhouette_ratio > 0.55:
        return reject("silhouette_ratio", silhouette_ratio=silhouette_ratio,
                      main_bbox=[bx, by, bw, bh], selected_contours=len(selected),
                      tile_px=[tile_w_i, tile_h_i], phase_px=[phase_x_i, phase_y_i],
                      color0=color0.tolist(), color1=color1.tolist(),
                      border_match=border_match, foreground_seed_ratio=foreground_seed_ratio)

    alpha = Image.fromarray(silhouette, "L").filter(ImageFilter.GaussianBlur(radius=1.0))
    return alpha, {
        "tile_px": [tile_w_i, tile_h_i],
        "grid_phase_px": [phase_x_i, phase_y_i],
        "grid_offset": grid_offset,
        "background_colors_rgb": [
            [int(round(v)) for v in color0],
            [int(round(v)) for v in color1],
        ],
        "axis_fit_scores": [score_x, score_y],
        "border_match_ratio": border_match,
        "silhouette_ratio": silhouette_ratio,
        "foreground_raw_ratio": foreground_raw_ratio,
        "foreground_seed_ratio": foreground_seed_ratio,
        "main_bbox": [bx, by, bw, bh],
        "selected_contours": len(selected),
        "opening_kernel_px": [7, 7],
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
    source_alpha_range = [int(source_alpha.min()), int(source_alpha.max())]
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
        # First handle flattened checkerboards; only then fall back to a plain corner key.
        checkerboard = detect_checkerboard_cutout(rgb)
        if checkerboard is not None:
            alpha, checker_metrics = checkerboard
            method = "checkerboard_grid_silhouette"
            background_ratio = 1.0 - checker_metrics["silhouette_ratio"]
        else:
            checker_metrics = None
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
                    f"{background_ratio:.2%} of the canvas and no checkerboard grid was detected"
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
        "source_alpha_extrema": source_alpha_range,
        "background_tolerance": 25 if method == "corner_connected_RGB_flood_fill" else None,
        "background_or_source_transparency_ratio": background_ratio,
        "checkerboard_metrics": checker_metrics if method == "checkerboard_grid_silhouette" else None,
        "edge_feather_px": 1.0 if method != "preserved_packed_RGBA_alpha" else "preserved",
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
