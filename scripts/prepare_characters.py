#!/usr/bin/env python3
"""Prepare original character scans for later manual rigging.

This first pass removes only the background. It deliberately does not invent
limb boundaries, redraw character details, or synthesize side/back views.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import zipfile
from pathlib import Path

from PIL import Image, ImageOps
from rembg import remove

ROOT = Path.cwd()
ZIP_PATH = ROOT / "reference" / "originals" / "orig-personazhi.zip"
EXTRACT = ROOT / ".work" / "originals"
OUT = ROOT / "production" / "assets" / "characters" / "prepared"
OUT.mkdir(parents=True, exist_ok=True)
EXTRACT.mkdir(parents=True, exist_ok=True)
ZIP_PATH.parent.mkdir(parents=True, exist_ok=True)

SOURCE_URL = os.environ["ORIGINALS_DOWNLOAD_URL"]
if not ZIP_PATH.exists():
    import urllib.request
    request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": "prostokvashino-character-pipeline"})
    with urllib.request.urlopen(request, timeout=90) as response, ZIP_PATH.open("wb") as target:
        shutil.copyfileobj(response, target)

if not zipfile.is_zipfile(ZIP_PATH):
    raise RuntimeError("Downloaded originals are not a valid ZIP archive")

with zipfile.ZipFile(ZIP_PATH) as archive:
    for member in archive.infolist():
        target = (EXTRACT / member.filename).resolve()
        if EXTRACT.resolve() not in target.parents and target != EXTRACT.resolve():
            raise RuntimeError(f"Unsafe archive path: {member.filename}")
    archive.extractall(EXTRACT)

mapping = {
    "IMG_1662.JPG": ("soviet", "fyodor"),
    "IMG_1663.JPG": ("soviet", "matroskin"),
    "IMG_1664.JPG": ("soviet", "sharik"),
    "IMG_1665.JPG": ("soviet", "pechkin"),
    "IMG_1666.JPG": ("modern", "pechkin"),
    "IMG_1667.JPG": ("modern", "fyodor"),
    "IMG_1668.JPG": ("modern", "matroskin"),
    "IMG_1669.JPG": ("modern", "sharik"),
    "IMG_1670.JPG": ("vasya-kurolesov", "kurochkin"),
}

def find_source(filename: str) -> Path:
    matches = list(EXTRACT.rglob(filename))
    if len(matches) != 1:
        raise RuntimeError(f"Expected exactly one {filename}, found {len(matches)}")
    return matches[0]

records = []
for filename, (era, character) in mapping.items():
    source = find_source(filename)
    with Image.open(source) as opened:
        original = ImageOps.exif_transpose(opened).convert("RGBA")
    cutout = remove(original)
    if cutout.mode != "RGBA":
        cutout = cutout.convert("RGBA")
    # Trim only fully transparent margins; retain the original pixels.
    alpha = cutout.getchannel("A")
    bbox = alpha.getbbox()
    if not bbox:
        raise RuntimeError(f"Background removal produced an empty image for {filename}")
    cutout = cutout.crop(bbox)
    destination = OUT / era / f"{character}.png"
    destination.parent.mkdir(parents=True, exist_ok=True)
    cutout.save(destination, optimize=True)
    records.append({
        "source": filename,
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "output": str(destination.relative_to(ROOT)),
        "size_px": list(cutout.size),
        "status": "background-removed; not yet split into rig parts",
    })

(OUT / "manifest.json").write_text(
    json.dumps({"method": "rembg foreground extraction", "characters": records}, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8",
)
print(f"Prepared {len(records)} character cutouts")
