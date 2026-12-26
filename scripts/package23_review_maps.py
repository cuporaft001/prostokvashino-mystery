#!/usr/bin/env python3
"""Gridded, upscaled review maps. Labels are ORIGINAL source pixel coordinates. Sources are read-only."""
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


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    info = {}
    for name, rel in SOURCES.items():
        im = Image.open(PREP / rel).convert("RGBA")
        w, h = im.size
        k = 1100 / max(w, h)
        big = im.resize((round(w * k), round(h * k)), Image.LANCZOS)
        base = Image.new("RGBA", big.size, (255, 0, 255, 255))  # magenta exposes transparency
        base.alpha_composite(big)
        layer = Image.new("RGBA", big.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        step = 50 if max(w, h) <= 900 else 100
        for x in range(0, w, step):
            d.line((x * k, 0, x * k, big.height), fill=(0, 0, 0, 90))
            d.text((x * k + 2, 2), str(x), fill=(0, 0, 0, 255), stroke_width=2, stroke_fill=(255, 255, 0, 255))
        for y in range(0, h, step):
            d.line((0, y * k, big.width, y * k), fill=(0, 0, 0, 90))
            d.text((2, y * k + 2), str(y), fill=(0, 0, 0, 255), stroke_width=2, stroke_fill=(255, 255, 0, 255))
        base.alpha_composite(layer)
        base.convert("RGB").quantize(128).save(OUT / f"{name}.png", optimize=True)
        info[name] = {"source": rel, "size": [w, h],
                      "alpha_extrema": list(im.getchannel("A").getextrema()),
                      "bbox": list(im.getchannel("A").getbbox())}
    (OUT / "sources.json").write_text(json.dumps(info, indent=2) + "\n")
    print(json.dumps(info))


if __name__ == "__main__":
    main()
