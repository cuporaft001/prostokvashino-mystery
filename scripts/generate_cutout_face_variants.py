#!/usr/bin/env python3
"""Build original-art facial cutout overlays for Package 1.

The source head alpha is kept byte-for-byte as the head_base alpha. Eye and mouth
areas are cleared with flat colours sampled from nearby cheek/forehead pixels;
no inpainting or generative redraw is used.
"""
import json
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
RIG = ROOT / "production/assets/characters/rigging"

ACTORS = {
    "fyodor": {
        "source": "production/assets/characters/prepared/soviet/fyodor.png",
        "eyes": [(35, 47), (64, 47)], "brows": [(35, 36), (64, 36)],
        "mouth": (51, 69), "eye_radii": (5, 7), "mouth_radii": (7, 5),
        "eye_samples": [(28, 57), (70, 57)], "mouth_sample": (57, 61),
        "iris": (35, 94, 139, 255), "outline": (52, 29, 24, 255),
        "mouth_ink": (88, 30, 34, 255), "fallback": (242, 151, 132, 255)
    },
    "matroskin": {
        "source": "production/assets/characters/prepared/soviet/matroskin.png",
        "eyes": [(108, 48), (133, 47)], "brows": [(108, 36), (133, 35)],
        "mouth": (124, 77), "eye_radii": (6, 8), "mouth_radii": (9, 6),
        "eye_samples": [(98, 61), (143, 61)], "mouth_sample": (112, 82),
        "iris": (42, 105, 61, 255), "outline": (29, 27, 25, 255),
        "mouth_ink": (42, 22, 23, 255), "fallback": (238, 235, 226, 255)
    },
    "fyodor_modern": {
        "source": "production/assets/characters/prepared/modern/fyodor.png",
        "eyes": [(63, 63), (94, 62)], "brows": [(63, 51), (94, 50)],
        "mouth": (79, 87), "eye_radii": (5, 7), "mouth_radii": (7, 5),
        "eye_samples": [(54, 75), (102, 74)], "mouth_sample": (71, 78),
        "iris": (47, 83, 119, 255), "outline": (52, 33, 27, 255),
        "mouth_ink": (92, 40, 42, 255), "fallback": (245, 181, 155, 255)
    }
}

def colour_at(image, point, fallback):
    x, y = point
    if not (0 <= x < image.width and 0 <= y < image.height):
        return fallback
    pixel = image.getpixel((x, y))
    if len(pixel) == 4 and pixel[3] < 128:
        return fallback
    return (pixel[0], pixel[1], pixel[2], 255)

def local(point, bbox):
    return (point[0] - bbox[0], point[1] - bbox[1])

def build(actor, spec):
    actor_root = RIG / actor
    parts = actor_root / "parts"
    manifest = json.loads((parts / "manifest.json").read_text(encoding="utf-8"))
    head_meta = next((p for p in manifest["parts"] if p["name"] == "head"), None)
    if not head_meta:
        raise RuntimeError(f"{actor}: generated cutout manifest has no head part")
    bbox = head_meta["bbox_px"]
    head_path = parts / "head.png"
    if not head_path.is_file():
        raise FileNotFoundError(f"{actor}: {head_path} is missing")
    head = Image.open(head_path).convert("RGBA")
    if head.size != (bbox[2] - bbox[0], bbox[3] - bbox[1]):
        raise RuntimeError(f"{actor}: head crop does not match manifest bbox")
    source = Image.open(ROOT / spec["source"]).convert("RGBA")
    alpha = head.getchannel("A").copy()
    base = head.copy()
    draw = ImageDraw.Draw(base)

    # Review-only source overlay: verifies authored facial landmarks against original pixels.
    review = head.copy()
    review_draw = ImageDraw.Draw(review)
    ex, ey = spec["eye_radii"]
    for index, center in enumerate(spec["eyes"], start=1):
        cx, cy = local(center, bbox)
        review_draw.ellipse((cx-ex-5, cy-ey-5, cx+ex+5, cy+ey+5),
                            outline=(255, 40, 40, 255), width=2)
        review_draw.line((cx-6, cy, cx+6, cy), fill=(255, 40, 40, 255), width=1)
        review_draw.line((cx, cy-6, cx, cy+6), fill=(255, 40, 40, 255), width=1)
        review_draw.text((cx+5, cy-ey-8), f"E{index}", fill=(255, 40, 40, 255))
    for index, center in enumerate(spec["brows"], start=1):
        cx, cy = local(center, bbox)
        review_draw.ellipse((cx-4, cy-4, cx+4, cy+4),
                            outline=(40, 100, 255, 255), width=2)
        review_draw.text((cx+4, cy-8), f"B{index}", fill=(40, 100, 255, 255))
    mcx_review, mcy_review = local(spec["mouth"], bbox)
    review_draw.ellipse((mcx_review-5, mcy_review-5, mcx_review+5, mcy_review+5),
                        outline=(30, 210, 80, 255), width=2)
    review_draw.text((mcx_review+6, mcy_review-8), "M", fill=(30, 210, 80, 255))
    review.save(parts / "face-landmarks-review.png", optimize=True)
    ex, ey = spec["eye_radii"]
    mx, my = spec["mouth_radii"]
    eye_colours = [colour_at(source, p, spec["fallback"]) for p in spec["eye_samples"]]
    mouth_colour = colour_at(source, spec["mouth_sample"], spec["fallback"])
    # One shared face anchor: every eye/brow/mouth overlay uses this exact head crop,
    # source bbox and pixel canvas. Feather only the small authored facial masks.
    from PIL import ImageFilter
    fill_mask = Image.new("L", head.size, 0)
    fill_draw = ImageDraw.Draw(fill_mask)
    for center in spec["eyes"]:
        cx, cy = local(center, bbox)
        fill_draw.ellipse((cx-ex-2, cy-ey-2, cx+ex+2, cy+ey+2), fill=255)
    mcx, mcy = local(spec["mouth"], bbox)
    fill_draw.ellipse((mcx-mx-2, mcy-my-2, mcx+mx+2, mcy+my+2), fill=255)
    feathered = fill_mask.filter(ImageFilter.GaussianBlur(radius=1.5))
    fill_layer = Image.new("RGBA", head.size, (0, 0, 0, 0))
    fill_pixels = Image.new("RGBA", head.size, (0, 0, 0, 0))
    fp = fill_pixels.load()
    # Per-eye cheek/forehead colours are placed on the same anchor canvas.
    for center, colour in zip(spec["eyes"], eye_colours):
        cx, cy = local(center, bbox)
        patch = Image.new("L", head.size, 0)
        ImageDraw.Draw(patch).ellipse((cx-ex-2, cy-ey-2, cx+ex+2, cy+ey+2), fill=255)
        patch = patch.filter(ImageFilter.GaussianBlur(radius=1.5))
        colour_layer = Image.new("RGBA", head.size, colour)
        fill_layer = Image.alpha_composite(fill_layer, Image.composite(colour_layer, Image.new("RGBA", head.size), patch))
    mouth_patch = Image.new("L", head.size, 0)
    ImageDraw.Draw(mouth_patch).ellipse((mcx-mx-2, mcy-my-2, mcx+mx+2, mcy+my+2), fill=255)
    mouth_patch = mouth_patch.filter(ImageFilter.GaussianBlur(radius=1.5))
    mouth_layer = Image.composite(Image.new("RGBA", head.size, mouth_colour),
                                  Image.new("RGBA", head.size), mouth_patch)
    fill_layer = Image.alpha_composite(fill_layer, mouth_layer)
    base = Image.alpha_composite(base, fill_layer)
    base.putalpha(alpha)
    base.save(parts / "head_base.png", optimize=True)
    (parts / "face-anchor.json").write_text(json.dumps({
        "coordinate_space": "head_cutout_canvas",
        "source_bbox_px": bbox,
        "canvas_px": list(head.size),
        "pivot_px": head_meta.get("pivot_px"),
        "shared_by": ["eyes", "brows", "mouth"],
        "edge_feather_px": 1.5
    }, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")

    root = parts / "face_variants"
    for group in ("eyes", "brows", "mouth"):
        (root / group).mkdir(parents=True, exist_ok=True)

    def blank():
        return Image.new("RGBA", head.size, (0, 0, 0, 0))

    # Four selectable eye states.
    for name in ("open", "blink", "laugh", "sad"):
        im = blank()
        d = ImageDraw.Draw(im)
        for center in spec["eyes"]:
            cx, cy = local(center, bbox)
            if name == "open":
                d.ellipse((cx-ex, cy-ey, cx+ex, cy+ey), fill=(250, 250, 245, 255), outline=spec["outline"], width=1)
                d.ellipse((cx-2, cy-3, cx+2, cy+4), fill=spec["iris"])
                d.ellipse((cx-1, cy-2, cx+1, cy+3), fill=(13, 16, 18, 255))
                d.ellipse((cx-2, cy-4, cx, cy-2), fill=(255, 255, 255, 255))
            elif name == "blink":
                d.line((cx-ex, cy, cx, cy+1, cx+ex, cy), fill=spec["outline"], width=2)
            elif name == "laugh":
                d.arc((cx-ex, cy-ey//2, cx+ex, cy+ey), 185, 355, fill=spec["outline"], width=2)
            else:
                d.ellipse((cx-ex, cy-ey//2, cx+ex, cy+ey//2), fill=(250, 250, 245, 255), outline=spec["outline"], width=1)
                d.ellipse((cx-2, cy+1, cx+2, cy+5), fill=spec["iris"])
                d.line((cx-ex, cy-ey//2, cx+ex, cy-ey//2+2), fill=spec["outline"], width=2)
        im.save(root / "eyes" / f"{name}.png", optimize=True)

    # Four brow shapes; these are independent of the eye textures.
    for name in ("neutral", "joy", "surprise", "sad"):
        im = blank()
        d = ImageDraw.Draw(im)
        for center in spec["brows"]:
            cx, cy = local(center, bbox)
            if name == "neutral":
                pts = [(cx-ex, cy+1), (cx, cy), (cx+ex, cy+1)]
            elif name == "joy":
                pts = [(cx-ex, cy+2), (cx, cy-2), (cx+ex, cy+2)]
            elif name == "surprise":
                pts = [(cx-ex, cy+1), (cx, cy-4), (cx+ex, cy+1)]
            else:
                pts = [(cx-ex, cy-2), (cx, cy+2), (cx+ex, cy-2)]
            d.line(pts, fill=spec["outline"], width=2)
        im.save(root / "brows" / f"{name}.png", optimize=True)

    # Five mouth shapes cover neutral, speech, surprise, joy and sadness.
    for name in ("closed", "open_a", "open_o", "smile", "sad"):
        im = blank()
        d = ImageDraw.Draw(im)
        if name == "closed":
            d.arc((mcx-mx, mcy-my//2, mcx+mx, mcy+my), 5, 175, fill=spec["mouth_ink"], width=2)
        elif name == "open_a":
            d.ellipse((mcx-mx+1, mcy-my, mcx+mx-1, mcy+my+2), fill=spec["mouth_ink"], outline=spec["outline"], width=1)
            d.ellipse((mcx-3, mcy+2, mcx+3, mcy+my), fill=(211, 100, 116, 255))
        elif name == "open_o":
            r = max(4, mx-2)
            d.ellipse((mcx-r, mcy-my, mcx+r, mcy+my), fill=spec["mouth_ink"], outline=spec["outline"], width=1)
        elif name == "smile":
            d.arc((mcx-mx, mcy-my, mcx+mx, mcy+my+2), 8, 172, fill=spec["mouth_ink"], width=2)
        else:
            d.arc((mcx-mx, mcy-my-1, mcx+mx, mcy+my+1), 188, 352, fill=spec["mouth_ink"], width=2)
        im.save(root / "mouth" / f"{name}.png", optimize=True)
    print(f"FACE_ASSETS_READY {actor}: eyes=4 brows=4 mouth=5 head_base=flat-sampled-alpha-preserved")

def main():
    for actor, spec in ACTORS.items():
        build(actor, spec)

if __name__ == "__main__":
    main()
