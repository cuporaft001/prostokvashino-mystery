#!/usr/bin/env python3
"""Render and validate the hand-authored SVG master artwork."""
from pathlib import Path
import xml.etree.ElementTree as ET
import cairosvg
from PIL import Image, ImageStat
import json

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "production/manual-art/cover-style-master.svg"
OUT = ROOT / "production/manual-art/rendered/cover-style-master.png"
META = ROOT / "production/manual-art/rendered/cover-style-master.json"

if not SOURCE.is_file():
    raise SystemExit(f"Missing SVG source: {SOURCE}")
tree = ET.parse(SOURCE)
root = tree.getroot()
if root.attrib.get("width") != "1000" or root.attrib.get("height") != "1400":
    raise SystemExit("Unexpected SVG canvas dimensions")
paths = len(root.findall(".//{http://www.w3.org/2000/svg}path"))
gradients = len(root.findall(".//{http://www.w3.org/2000/svg}linearGradient")) + len(root.findall(".//{http://www.w3.org/2000/svg}radialGradient"))
if paths < 50 or gradients < 5:
    raise SystemExit(f"Artwork structure too sparse: paths={paths}, gradients={gradients}")
OUT.parent.mkdir(parents=True, exist_ok=True)
cairosvg.svg2png(url=str(SOURCE), write_to=str(OUT), output_width=1000, output_height=1400)
with Image.open(OUT) as im:
    im.load()
    if im.size != (1000, 1400):
        raise SystemExit(f"Bad raster size: {im.size}")
    rgb = im.convert("RGB")
    stats = ImageStat.Stat(rgb)
    unique_sampled = len(set(rgb.resize((100, 140)).getdata()))
    if unique_sampled < 120:
        raise SystemExit(f"Color variation too low: {unique_sampled}")
    metadata = {
        "source": str(SOURCE.relative_to(ROOT)),
        "output": str(OUT.relative_to(ROOT)),
        "width": im.width,
        "height": im.height,
        "svg_paths": paths,
        "gradients": gradients,
        "sampled_colors": unique_sampled,
        "mean_rgb": [round(x, 2) for x in stats.mean],
        "status": "rendered_and_structurally_validated"
    }
META.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(metadata, ensure_ascii=False))
