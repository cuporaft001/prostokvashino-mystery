#!/usr/bin/env python3
"""Create full-resolution coordinate maps and conservative corner-background trials."""
import json
from pathlib import Path
from collections import deque
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"build/package2-coordinate-maps"
OUT.mkdir(parents=True,exist_ok=True)
SOURCES={
 "modern_sharik":"production/assets/characters/prepared/modern/sharik.png",
 "modern_matroskin":"production/assets/characters/prepared/modern/matroskin.png",
 "modern_pechkin":"production/assets/characters/prepared/modern/pechkin.png",
 "kurochkin":"production/assets/characters/prepared/vasya-kurolesov/kurochkin.png",
 "soviet_sharik":"production/assets/characters/prepared/soviet/sharik.png",
 "soviet_pechkin":"production/assets/characters/prepared/soviet/pechkin.png",
 "ded_moroz":"production/assets/characters/prepared/holiday/ded-moroz.png",
 "snegurochka":"production/assets/characters/prepared/holiday/snegurochka.png",
}
STEP=25
def flood_corner(im, seeds, tol=25):
    rgba=np.asarray(im.convert("RGBA")).copy()
    rgb=rgba[:,:,:3].astype(np.int16)
    alpha=rgba[:,:,3]
    h,w=alpha.shape
    visited=np.zeros((h,w),dtype=bool)
    q=deque()
    for x,y in seeds:
        if 0<=x<w and 0<=y<h and alpha[y,x]>0:
            q.append((x,y))
    # Each corner seed is evaluated against its own local corner color, preventing
    # a single global color from eating unrelated regions.
    seed_colors=[rgb[y,x].copy() for x,y in seeds if 0<=x<w and 0<=y<h and alpha[y,x]>0]
    if not seed_colors: return im.copy(),0
    while q:
        x,y=q.popleft()
        if visited[y,x] or alpha[y,x]==0: continue
        if not any(np.max(np.abs(rgb[y,x]-c))<=tol for c in seed_colors): continue
        visited[y,x]=True
        if x: q.append((x-1,y))
        if x+1<w: q.append((x+1,y))
        if y: q.append((x,y-1))
        if y+1<h: q.append((x,y+1))
    # Remove only the connected region; feather a one-pixel boundary inward.
    mask=Image.fromarray((visited*255).astype("uint8"),"L")
    edge=mask.filter(ImageFilter.MinFilter(3))
    edge_np=np.asarray(edge)
    # fully remove the interior and soften only the one-pixel boundary.
    a=rgba[:,:,3].astype(np.float32)
    a[visited]=0
    boundary=visited & (edge_np==0)
    if boundary.any():
        a[boundary]=rgba[:,:,3][boundary].astype(np.float32)*0.35
    rgba[:,:,3]=np.clip(a,0,255).astype("uint8")
    return Image.fromarray(rgba,"RGBA"),int(visited.sum())

def coordinate_map(im,name):
    w,h=im.size
    scale=1
    canvas=im.convert("RGBA").copy()
    overlay=Image.new("RGBA",(w,h),(0,0,0,0))
    d=ImageDraw.Draw(overlay)
    # Fine 25px grid, stronger axes every 50px and labels along top/left margins.
    for x in range(0,w,STEP):
        major=(x%50==0)
        d.line((x,0,x,h),fill=(255,70,30,125 if major else 55),width=2 if major else 1)
        if x%50==0: d.text((x+2,2),str(x),fill=(255,255,0,255),stroke_width=1,stroke_fill=(0,0,0,255))
    for y in range(0,h,STEP):
        major=(y%50==0)
        d.line((0,y,w,y),fill=(30,210,255,125 if major else 55),width=2 if major else 1)
        if y%50==0: d.text((2,y+2),str(y),fill=(255,255,0,255),stroke_width=1,stroke_fill=(0,0,0,255))
    canvas.alpha_composite(overlay)
    canvas.save(OUT/f"{name}-coordinates-25px.png",optimize=True)
    # Also export a numbered coordinate index at the image edges for machine reading.
    (OUT/f"{name}-coordinates.json").write_text(json.dumps({
      "name":name,"width":w,"height":h,"origin":"top-left","grid_step_px":STEP,
      "major_axis_label_step_px":50,"x_ticks":list(range(0,w,50)),
      "y_ticks":list(range(0,h,50))
    },indent=2)+"\n")

records=[]
for name,rel in SOURCES.items():
    path=ROOT/rel
    if not path.is_file(): raise SystemExit(f"MISSING_SOURCE {rel}")
    im=Image.open(path).convert("RGBA")
    coordinate_map(im,name)
    row={"name":name,"source":rel,"size_px":list(im.size),"map":f"{name}-coordinates-25px.png"}
    if name in ("kurochkin","soviet_pechkin"):
        w,h=im.size
        seeds=([(0,h-1),(w-1,h-1)] if name=="kurochkin" else
               [(0,0),(w-1,0),(0,h-1),(w-1,h-1)])
        cleaned,removed=flood_corner(im,seeds,25)
        out=OUT/f"{name}-corner-cleanup-trial.png"
        cleaned.save(out,optimize=True)
        # Red contour overlay: original alpha boundary; cyan: trial boundary.
        orig=im.getchannel("A").filter(ImageFilter.FIND_EDGES)
        new=cleaned.getchannel("A").filter(ImageFilter.FIND_EDGES)
        diff=Image.new("RGBA",im.size,(0,0,0,0))
        da=ImageDraw.Draw(diff)
        oa=np.asarray(orig); na=np.asarray(new)
        ys,xs=np.where((oa>20)|(na>20))
        for x,y in zip(xs.tolist(),ys.tolist()):
            if oa[y,x]>20: da.point((x,y),fill=(255,40,40,190))
            if na[y,x]>20: da.point((x,y),fill=(0,230,255,220))
        preview=Image.new("RGBA",im.size,(48,48,48,255))
        preview.alpha_composite(im)
        preview.alpha_composite(diff)
        preview.save(OUT/f"{name}-overlay-diff.png",optimize=True)
        row.update({"cleanup_trial":out.name,"overlay_diff":f"{name}-overlay-diff.png",
                    "floodfill_pixels":removed,"seed_corners":seeds,
                    "warning":"Automated trial only; inspect overlay before accepting source replacement."})
    records.append(row)
(OUT/"manifest.json").write_text(json.dumps({"grid_step_px":STEP,"actors":records},ensure_ascii=False,indent=2)+"\n")
print(json.dumps({"output":str(OUT),"actors":records},ensure_ascii=False))
