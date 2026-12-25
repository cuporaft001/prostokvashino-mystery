#!/usr/bin/env python3
"""Non-destructive asset preparation. The originals ZIP is only read; output goes to
production/prepared-assets, previews and reports. Background = near-border-colour pixels
CONNECTED to the image edge, so white details enclosed by outlines are kept.
White parts whose outline has a gap can still leak: check the comparison sheet."""
import hashlib, io, json, zipfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageOps
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / 'reference/originals/orig-personazhi.zip'
OLD = ROOT / 'production/assets/characters/prepared'
OUT = ROOT / 'production/prepared-assets'
REP = ROOT / 'production/reports'
TOL = 28
MAP = {'IMG_1662': ('soviet', 'fyodor'), 'IMG_1663': ('soviet', 'matroskin'), 'IMG_1664': ('soviet', 'sharik'),
       'IMG_1665': ('soviet', 'pechkin'), 'IMG_1666': ('modern', 'pechkin'), 'IMG_1667': ('modern', 'fyodor'),
       'IMG_1668': ('modern', 'matroskin'), 'IMG_1669': ('modern', 'sharik'), 'IMG_1670': ('vasya-kurolesov', 'kurochkin')}

def sha(b):
    return hashlib.sha256(b).hexdigest()

def sources():
    with zipfile.ZipFile(ZIP) as z:
        names = {Path(n).stem.upper(): n for n in z.namelist()
                 if n.lower().endswith(('.jpg', '.jpeg')) and '__MACOSX' not in n}
        for stem, (era, name) in MAP.items():
            yield era, name, names[stem], z.read(names[stem])
    for p in sorted((OLD / 'special').glob('*.png')):
        yield 'special', p.stem, str(p.relative_to(ROOT)), p.read_bytes()

def mask_of(img):
    a = np.array(img)
    rgb, alpha = a[..., :3].astype(int), a[..., 3]
    if (alpha < 250).mean() > 0.02:
        return alpha > 0, 'existing-alpha', 0
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    bg = np.median(border, axis=0)
    if (np.abs(border - bg).max(1) <= TOL).mean() < 0.55:
        return np.ones(alpha.shape, bool), 'manual-mask-required', 0
    like = np.abs(rgb - bg).max(2) <= TOL
    lab, _ = ndimage.label(like)
    edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    background = np.isin(lab, edge[edge > 0])
    inner, n = ndimage.label(like & ~background)
    holes = int((np.bincount(inner.ravel())[1:] > 40).sum()) if n else 0
    return ~background, 'edge-connected-fill', holes

def find_offset(src, old):
    """Locate the old tight cutout inside its original."""
    W, H = src.size
    w, h = old.size
    if w > W or h > H:
        return None, None
    s = np.array(src)[..., :3].astype(np.int16)
    o = np.array(old)
    ys, xs = np.nonzero(o[..., 3] > 240)
    pick = np.random.RandomState(0).choice(len(ys), min(500, len(ys)), replace=False)
    ys, xs = ys[pick], xs[pick]
    vals = o[ys, xs, :3].astype(np.int16)
    err, dx, dy = min((np.abs(s[ys + dy, xs + dx] - vals).mean(), dx, dy)
                      for dy in range(H - h + 1) for dx in range(W - w + 1))
    return (dx, dy), float(err)

def checker(size):
    w, h = size
    y, x = np.mgrid[0:h, 0:w]
    c = np.where(((x // 8) + (y // 8)) % 2, 90, 150).astype(np.uint8)
    return Image.fromarray(np.dstack([c, c, c, np.full_like(c, 255)]))

def main():
    REP.mkdir(parents=True, exist_ok=True)
    records, rows = [], []
    zip_before = sha(ZIP.read_bytes())
    for era, name, src_name, data in sources():
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert('RGBA')
        W, H = img.size
        fg, method, holes = mask_of(img)
        out = np.array(img)
        out[..., 3] = np.where(fg, out[..., 3], 0)
        pad = max(16, round(0.1 * max(W, H)))
        canvas = Image.new('RGBA', (W + 2 * pad, H + 2 * pad), (0, 0, 0, 0))
        canvas.paste(Image.fromarray(out), (pad, pad))
        dest = OUT / era / (name + '.png')
        dest.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(dest)
        edges = {}
        if method != 'manual-mask-required':
            for side, line in (('top', fg[0]), ('bottom', fg[-1]), ('left', fg[:, 0]), ('right', fg[:, -1])):
                if line.sum() > 2:
                    edges[side] = int(line.sum())
        rec = {'id': era + '-' + name, 'source': src_name, 'source_sha256': sha(data), 'source_size': [W, H],
               'output': str(dest.relative_to(ROOT)), 'padding': pad, 'method': method,
               'enclosed_background_like_regions': holes, 'silhouette_touches_source_edge_px': edges}
        tiles = [img, Image.alpha_composite(checker((W, H)), Image.fromarray(out))]
        old_path = OLD / era / (name + '.png')
        if era != 'special' and old_path.exists():
            old = Image.open(old_path).convert('RGBA')
            off, err = find_offset(img, old)
            if off:
                placed = Image.new('RGBA', (W, H), (0, 0, 0, 0))
                placed.paste(old, off)
                oa = np.array(placed)[..., 3] > 127
                lost = fg & ~oa
                white = np.array(img)[..., :3].min(2) > 200
                rec['old_cutout'] = {'offset': list(off), 'match_error': round(err, 2)}
                if method != 'manual-mask-required':
                    rec['old_cutout'].update(missing_vs_new_px=int(lost.sum()),
                                             missing_white_px=int((lost & white).sum()),
                                             extra_vs_new_px=int((oa & ~fg).sum()))
                diff = np.array(img)
                diff[lost] = (255, 0, 0, 255)
                diff[oa & ~fg] = (0, 80, 255, 255)
                tiles += [Image.alpha_composite(checker((W, H)), placed), Image.fromarray(diff)]
        records.append(rec)
        row = Image.new('RGB', (1320, 360), 'white')
        for i, t in enumerate(tiles):
            t = t.copy()
            t.thumbnail((320, 330))
            row.paste(t.convert('RGB'), (i * 330, 24))
        ImageDraw.Draw(row).text((4, 4), rec['id'] + '  original | new | old | diff (red=old missing, blue=old extra)', fill='black')
        rows.append(row)
    sheet = Image.new('RGB', (1320, 360 * len(rows)), 'white')
    for i, r in enumerate(rows):
        sheet.paste(r, (0, 360 * i))
    (ROOT / 'production/previews').mkdir(parents=True, exist_ok=True)
    sheet.save(ROOT / 'production/previews/assets-comparison.png')
    assert sha(ZIP.read_bytes()) == zip_before, 'original ZIP changed'
    (REP / 'assets.json').write_text(json.dumps({'zip_sha256': zip_before, 'assets': records}, ensure_ascii=False, indent=1))
    for r in records:
        print(r['id'], r['method'], r['silhouette_touches_source_edge_px'], r.get('old_cutout'))

if __name__ == '__main__':
    main()
