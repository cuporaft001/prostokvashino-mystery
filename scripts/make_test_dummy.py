#!/usr/bin/env python3
"""Draws a layered TEST DUMMY (not a film character) to prove the rig code end to end."""
import json
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'production/layers/test-dummy'
W, H = 400, 500
layers, bones = [], [['root', [200, 495], [200, 450], None, 0, 0], ['hips', [200, 320], [200, 290], 'root', -20, 20],
                     ['spine', [200, 290], [200, 180], 'hips', -20, 20], ['head', [200, 175], [200, 60], 'spine', -30, 30]]

def layer(name, z, chain, parent, draw, variant=None):
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    draw(ImageDraw.Draw(im))
    im.save(OUT / (name + '.png'))
    x0, y0, x1, y1 = im.getbbox()
    layers.append({'name': name, 'z': z, 'chain': chain, 'parent': parent, 'image': name + '.png', 'variant': variant,
                   'polygon': [[x0 - 2, y0 - 2], [x1 + 2, y0 - 2], [x1 + 2, y1 + 2], [x0 - 2, y1 + 2]]})

def limb(prefix, names, pts, parent, z, width, colour):
    for i, n in enumerate(names):
        bones.append([n + prefix, pts[i], pts[i + 1], names[i - 1] + prefix if i else parent, -130, 130])
    def draw(d):
        d.line([tuple(p) for p in pts], fill=colour, width=width, joint='curve')
        for x, y in pts:
            d.ellipse([x - width / 2, y - width / 2, x + width / 2, y + width / 2], fill=colour)
    layer('limb_' + names[0] + prefix, z, [n + prefix for n in names], parent, draw)

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for s, sx in (('.R', -1), ('.L', 1)):
        limb(s, ['upper_arm', 'forearm', 'hand'], [[200 + sx * 50, 200], [200 + sx * 80, 255], [200 + sx * 92, 310], [200 + sx * 95, 335]], 'spine', 3, 30, (60, 120, 200, 255))
        limb(s, ['thigh', 'shin', 'foot'], [[200 + sx * 28, 320], [200 + sx * 34, 395], [200 + sx * 36, 462], [200 + sx * 62, 468]], 'hips', 0, 34, (60, 70, 90, 255))
    layer('torso', 1, ['spine'], 'hips', lambda d: d.rounded_rectangle([140, 170, 260, 340], 40, fill=(200, 80, 60, 255)))
    layer('head', 4, ['head'], 'spine', lambda d: d.ellipse([135, 55, 265, 190], fill=(240, 200, 170, 255), outline='black', width=3))
    dark = (30, 20, 20, 255)
    faces = ['neutral', 'smile', 'surprise', 'sad', 'angry']
    for i, e in enumerate(faces):
        def eyes(d, e=e):
            r = 11 if e == 'surprise' else 7
            for x in (175, 225):
                d.ellipse([x - r, 110 - r, x + r, 110 + r], fill=dark)
        def brows(d, e=e):
            tilt = {'sad': -7, 'angry': 7}.get(e, 0)
            y = 82 if e == 'surprise' else 92
            d.line([(163, y - tilt), (188, y + tilt)], fill=dark, width=4)
            d.line([(212, y + tilt), (237, y - tilt)], fill=dark, width=4)
        layer('eyes_' + e, 5, ['head'], 'spine', eyes, ['expression', i])
        layer('brows_' + e, 5, ['head'], 'spine', brows, ['expression', i])
    mouths = [lambda d: d.line([(180, 155), (220, 155)], fill=dark, width=4),
              lambda d: d.arc([172, 125, 228, 168], 20, 160, fill=dark, width=5),
              lambda d: d.ellipse([188, 142, 212, 172], fill=dark),
              lambda d: d.arc([175, 148, 225, 185], 200, 340, fill=dark, width=5),
              lambda d: d.polygon([(178, 162), (200, 147), (222, 162)], fill=dark),
              lambda d: d.ellipse([178, 146, 222, 170], fill=dark),
              lambda d: d.ellipse([190, 148, 210, 168], fill=dark),
              lambda d: d.ellipse([175, 151, 225, 162], fill=dark)]
    for i, m in enumerate(mouths):
        # 0-4 follow expressions; 5=A, 6=O, 7=E visemes
        layer('mouth_%d' % i, 6, ['head'], 'spine', m, ['mouth', i])
    (OUT / 'rig.json').write_text(json.dumps({'actor': 'test-dummy', 'size': [W, H], 'bones': bones, 'layers': layers}))

if __name__ == '__main__':
    main()
