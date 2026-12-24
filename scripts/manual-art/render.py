#!/usr/bin/env python3
"""Render the hand-authored picture-book artwork and apply a restrained printed-gouache finish."""
from pathlib import Path
import xml.etree.ElementTree as ET
import cairosvg
from PIL import Image, ImageStat, ImageDraw, ImageFilter, ImageChops
import json, random, math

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

# The finish is deliberately subtle: fibrous paper, pigment granulation,
# broken dry-brush flecks and a slight warm print response. No generated imagery.
random.seed(24061224)
with Image.open(OUT) as src:
    im = src.convert("RGB")
    w, h = im.size
    if im.size != (1000, 1400):
        raise SystemExit(f"Bad raster size: {im.size}")

    # Fine paper grain: monochrome noise, low opacity, no plastic blur.
    noise = Image.effect_noise((w, h), 21).convert("L")
    noise_rgb = Image.merge("RGB", (noise, noise, noise))
    im = Image.blend(im, noise_rgb, 0.045)

    # Warm, uneven pigment bloom on the paper, kept below the character detail.
    wash = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wash, "RGBA")
    for i in range(260):
        x = random.randint(-40, w + 40)
        y = random.randint(-40, h + 40)
        rx = random.randint(5, 48)
        ry = random.randint(3, 25)
        tint = random.choice([(244, 205, 126, 9), (255, 242, 197, 12), (122, 102, 69, 5), (198, 155, 95, 7)])
        wd.ellipse((x-rx, y-ry, x+rx, y+ry), fill=tint)
    wash = wash.filter(ImageFilter.GaussianBlur(7))
    im = Image.alpha_composite(im.convert("RGBA"), wash).convert("RGB")

    # Dry-brush flecks, aligned in short strokes rather than a repeating digital pattern.
    flecks = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(flecks, "RGBA")
    for i in range(1800):
        x = random.randrange(w); y = random.randrange(h)
        length = random.randint(2, 10)
        shade = random.choice([(91, 67, 45, 16), (255, 249, 218, 27), (119, 91, 57, 12)])
        fd.line((x, y, x + length, y + random.choice([-1, 0, 1])), fill=shade, width=1)
    im = Image.alpha_composite(im.convert("RGBA"), flecks).convert("RGB")

    # Slightly soften digital-perfect edges while preserving ink readability.
    softened = im.filter(ImageFilter.GaussianBlur(0.28))
    im = Image.blend(im, softened, 0.22)
    im.save(OUT, format="PNG", optimize=True)

with Image.open(OUT) as im:
    im.load()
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
        "finish": "subtle_warm_paper_grain_pigment_wash_dry_brush",
        "status": "rendered_and_structurally_validated"
    }
META.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
print(json.dumps(metadata, ensure_ascii=False))
