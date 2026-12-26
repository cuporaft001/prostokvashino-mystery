#!/usr/bin/env python3
"""Audit source alpha geometry and create a review contact sheet.

This intentionally does NOT infer anatomical cutout polygons or write rig.json:
silhouette bounds cannot identify internal joints or occluded anatomy.
"""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/package2-source-audit"
OUT.mkdir(parents=True, exist_ok=True)
SOURCES = {
    "modern_sharik": "production/assets/characters/prepared/modern/sharik.png",
    "modern_matroskin": "production/assets/characters/prepared/modern/matroskin.png",
    "modern_pechkin": "production/assets/characters/prepared/modern/pechkin.png",
    "kurochkin": "production/assets/characters/prepared/vasya-kurolesov/kurochkin.png",
    "soviet_sharik": "production/assets/characters/prepared/soviet/sharik.png",
    "soviet_pechkin": "production/assets/characters/prepared/soviet/pechkin.png",
    "ded_moroz": "production/assets/characters/prepared/holiday/ded-moroz.png",
    "snegurochka": "production/assets/characters/prepared/holiday/snegurochka.png",
}
CELL_W, CELL_H = 480, 330
sheet = Image.new("RGB", (CELL_W * 4, CELL_H * 2), (48, 48, 48))
draw = ImageDraw.Draw(sheet)
records = []
for index, (name, rel) in enumerate(SOURCES.items()):
    path = ROOT / rel
    if not path.is_file():
        raise SystemExit(f"MISSING_SOURCE {rel}")
    im = Image.open(path).convert("RGBA")
    alpha = im.getchannel("A")
    bbox = alpha.getbbox()
    if bbox is None:
        raise SystemExit(f"EMPTY_ALPHA {rel}")
    corners = {
        "top_left": alpha.getpixel((0, 0)),
        "top_right": alpha.getpixel((im.width - 1, 0)),
        "bottom_left": alpha.getpixel((0, im.height - 1)),
        "bottom_right": alpha.getpixel((im.width - 1, im.height - 1)),
    }
    hist = alpha.getextrema()
    record = {
        "name": name, "path": rel, "size_px": [im.width, im.height],
        "alpha_bbox_xyxy": list(bbox), "alpha_extrema": list(hist),
        "alpha_zero_pixels": sum(1 for p in alpha.getdata() if p == 0),
        "alpha_nonzero_pixels": sum(1 for p in alpha.getdata() if p > 0),
        "corner_alpha": corners,
        "all_corners_fully_transparent": all(v == 0 for v in corners.values()),
    }
    records.append(record)
    col, row = index % 4, index // 4
    x0, y0 = col * CELL_W, row * CELL_H
    draw.text((x0 + 12, y0 + 8), f"{name}  {im.width}x{im.height}", fill=(255,255,255))
    thumb = im.copy()
    thumb.thumbnail((220, 270), Image.Resampling.LANCZOS)
    # Checkerboard-backed original.
    panel = Image.new("RGBA", (220, 270), (95,95,95,255))
    checker = ImageDraw.Draw(panel)
    for yy in range(0,270,20):
        for xx in range(0,220,20):
            if (xx//20 + yy//20) % 2:
                checker.rectangle((xx,yy,xx+19,yy+19), fill=(135,135,135,255))
    panel.alpha_composite(thumb, ((220-thumb.width)//2,(270-thumb.height)//2))
    sheet.paste(panel.convert("RGB"), (x0+10,y0+42))
    mask = alpha.copy()
    mask.thumbnail((220,270), Image.Resampling.NEAREST)
    mp = Image.new("L",(220,270),0)
    mp.paste(mask,((220-mask.width)//2,(270-mask.height)//2))
    sheet.paste(Image.merge("RGB",(mp,mp,mp)),(x0+245,y0+42))
    draw.text((x0+12,y0+315),f"bbox={bbox} corners={list(corners.values())}",fill=(255,220,120))
report = {
    "purpose": "Source silhouette/alpha audit only; no anatomical segmentation inferred.",
    "actors_package2": records[:6],
    "holiday_alpha_audit": records[6:],
    "holiday_all_corners_transparent": all(x["all_corners_fully_transparent"] for x in records[6:]),
}
(OUT / "source-alpha-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
sheet.save(OUT / "package2-source-contact-sheet.png", optimize=True)
print(json.dumps(report,ensure_ascii=False))
print("CONTACT_SHEET", OUT / "package2-source-contact-sheet.png")
