#!/usr/bin/env python3
"""validate_assets.py assets | rigs. Exit code 1 on any failed check."""
import hashlib, io, json, sys, zipfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[1]
REP = ROOT / 'production/reports'
TESTS = ROOT / 'production/rig-tests/pipeline'
errors = []

def check(ok, msg):
    if not ok:
        errors.append(msg)

def assets():
    data = json.loads((REP / 'assets.json').read_text())
    z = zipfile.ZipFile(ROOT / 'reference/originals/orig-personazhi.zip')
    check(len(data['assets']) == 11, 'expected 11 assets')
    for r in data['assets']:
        raw = z.read(r['source']) if r['source'] in z.namelist() else (ROOT / r['source']).read_bytes()
        check(hashlib.sha256(raw).hexdigest() == r['source_sha256'], r['id'] + ': source changed')
        src = np.array(ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert('RGBA'))
        out = np.array(Image.open(ROOT / r['output']).convert('RGBA'))
        p = r['padding']
        inner = out[p:-p, p:-p]
        if inner.shape != src.shape:
            check(False, r['id'] + ': size/proportion mismatch')
            continue
        keep = inner[..., 3] > 0
        check(np.array_equal(inner[..., :3][keep], src[..., :3][keep]), r['id'] + ': pixels altered')
        a = out[..., 3].copy()
        a[p:-p, p:-p] = 0
        check(not a.any(), r['id'] + ': padding not transparent')
        check(keep.mean() > 0.03, r['id'] + ': almost empty')

def rigs():
    built = json.loads((REP / 'rig-build.json').read_text())
    summary = {}
    for actor, info in built['built'].items():
        d = TESTS / actor
        res = json.loads((d / 'results.json').read_text())
        check((ROOT / info['blend']).stat().st_size > 50000, actor + ': blend missing')
        ims = {n: np.array(Image.open(d / (n + '.png')).convert('RGBA')) for n in res['poses']}
        neutral = ims['neutral'][..., 3] > 30
        gaps = {}
        for n, pose in res['poses'].items():
            al = ims[n][..., 3] > 30
            check(not (al[0].any() or al[-1].any() or al[:, 0].any() or al[:, -1].any()), actor + '/' + n + ': clipped by frame')
            if n != 'neutral':
                changed = int((np.abs(ims[n].astype(int) - ims['neutral'].astype(int)).max(2) > 40).sum())
                check(changed > 20, actor + '/' + n + ': picture did not change')
            for joint, (x, y) in pose['pivots'].items():
                nx, ny = res['poses']['neutral']['pivots'][joint]
                base = neutral[int(ny) - 4:int(ny) + 5, int(nx) - 4:int(nx) + 5].mean()
                now = al[int(y) - 4:int(y) + 5, int(x) - 4:int(x) + 5].mean()
                if now < base - 0.15:
                    gaps.setdefault(n, []).append([joint, round(float(base), 2), round(float(now), 2)])
        check(not gaps, actor + ': gaps at joints ' + json.dumps(gaps))
        for k, v in res['checks'].items():
            check(v['ok'], actor + ': rig check failed ' + k + ' ' + json.dumps(v))
        names = list(ims)
        sheet = Image.new('RGB', (1200, (len(names) + 3) // 4 * 320), (60, 80, 100))
        for i, n in enumerate(names):
            t = Image.fromarray(ims[n]).resize((300, 300))
            x, y = i % 4 * 300, i // 4 * 320
            sheet.paste(t, (x, y + 20), t)
            ImageDraw.Draw(sheet).text((x + 6, y + 6), n, fill='white')
        sheet.save(ROOT / 'production/previews' / (actor + '-contact-sheet.png'))
        summary[actor] = {'poses': names, 'joint_gaps': gaps, 'checks': res['checks']}
    (REP / 'rig-validation.json').write_text(json.dumps(summary, indent=1))

if __name__ == '__main__':
    {'assets': assets, 'rigs': rigs}[sys.argv[1]]()
    (REP / ('errors-' + sys.argv[1] + '.json')).write_text(json.dumps(errors, indent=1))
    print('\n'.join(errors) or 'ALL CHECKS PASSED')
    sys.exit(1 if errors else 0)
