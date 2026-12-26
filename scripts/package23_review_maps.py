#!/usr/bin/env python3
"""Gridded review maps at 1100px (longest side). Labels are source pixels. Sources are read-only."""
import json
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
PREP = ROOT / "production/assets/characters/prepared"
OUT = ROOT / "production/assets/characters/rigging/previews/package23/maps"
SOURCES = {
    "soviet_sharik": "soviet/sharik.png",
    "modern_sharik": "modern/sharik.png",
    "modern_matroskin": "modern/matroskin.png",
    "modern_pechkin": "modern/pechkin.png",
    "kurochkin": "vasya-kurolesov/kurochkin.png",
    "soviet_pechkin": "soviet/pechkin.png",
    "ded_moroz": "holiday/ded-moroz.png",
    "snegurochka": "holiday/snegurochka.png",
}


def crop_box(name, im):
    """Holiday plates are mostly empty canvas: work inside the alpha bounding box."""
    if name in ("ded_moroz", "snegurochka"):
        return im.getchannel("A").point(lambda a: 255 if a > 20 else 0).getbbox()
    return (0, 0, im.width, im.height)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    info = {}
    for name, rel in SOURCES.items():
        im = Image.open(PREP / rel).convert("RGBA")
        box = crop_box(name, im)
        part = im.crop(box)
        w, h = part.size
        k = 1100 / max(w, h)
        big = part.resize((round(w * k), round(h * k)), Image.LANCZOS)
        base = Image.new("RGBA", big.size, (255, 0, 255, 255))
        base.alpha_composite(big)
        d = ImageDraw.Draw(base)
        for v in range(0, 1100, 100):
            d.line((v, 0, v, big.height), fill=(0, 0, 0, 255))
            d.line((0, v, big.width, v), fill=(0, 0, 0, 255))
            d.text((v + 2, 2), str(v), fill=(0, 0, 0, 255), stroke_width=2, stroke_fill=(255, 255, 0, 255))
            d.text((2, v + 2), str(v), fill=(0, 0, 0, 255), stroke_width=2, stroke_fill=(255, 255, 0, 255))
        base.convert("RGB").quantize(128).save(OUT / f"{name}.png", optimize=True)
        info[name] = {"source": rel, "crop": list(box), "map_scale": k, "grid": "map pixels"}
    (OUT / "sources.json").write_text(json.dumps(info, indent=2) + "\n")
    print(json.dumps(info))


if __name__ == "__main__":
    main()
