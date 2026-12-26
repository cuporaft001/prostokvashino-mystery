#!/usr/bin/env python3
"""Generate a neutral Sharik head and switchable eye/mouth overlay PNGs."""
import json
import subprocess
import sys
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[1]
RIG=ROOT/"production/assets/characters/rigging/sharik"
SOURCE=ROOT/"production/assets/characters/prepared/soviet/sharik.png"

def main():
    manifest=json.loads((RIG/"parts/manifest.json").read_text(encoding="utf-8"))
    meta=next(p for p in manifest["parts"] if p["name"]=="head")
    x0,y0,x1,y1=meta["bbox_px"]
    src=Image.open(SOURCE).convert("RGBA")
    rgb=np.array(src.convert("RGB"))
    mask=np.zeros(rgb.shape[:2],np.uint8)
    # Source-canvas coordinates: eye and mouth only; nose is deliberately excluded.
    for x,y,rx,ry in ((174,91,13,18),(205,90,13,18),(190,151,17,19)):
        cv2.ellipse(mask,(x,y),(rx,ry),0,0,360,255,-1)
    repaired=cv2.inpaint(rgb,mask,4,cv2.INPAINT_TELEA)
    alpha=np.array(src.getchannel("A"))
    head_alpha=np.array(Image.open(RIG/"parts/head.png").convert("RGBA").getchannel("A"))
    base=Image.fromarray(np.dstack((repaired,alpha)),"RGBA").crop((x0,y0,x1,y1))
    base.putalpha(Image.fromarray(head_alpha))
    base.save(RIG/"parts/head_base.png",optimize=True)
    root=RIG/"parts/face_variants"
    (root/"eyes").mkdir(parents=True,exist_ok=True)
    (root/"mouth").mkdir(parents=True,exist_ok=True)
    def blank(): return Image.new("RGBA",(x1-x0,y1-y0),(0,0,0,0))
    def p(x,y): return (x-x0,y-y0)
    centers=((174,91),(205,90))
    for name in ("open","blink","laugh"):
        im=blank(); d=ImageDraw.Draw(im)
        for cx,cy in centers:
            px,py=p(cx,cy)
            if name=="open":
                d.ellipse((px-10,py-15,px+10,py+15),fill=(250,250,245,255),outline=(35,25,20,255),width=2)
                d.ellipse((px-5,py-8,px+5,py+8),fill=(45,105,155,255))
                d.ellipse((px-2,py-5,px+2,py+5),fill=(12,15,18,255))
                d.ellipse((px-3,py-7,px,py-4),fill=(255,255,255,255))
            elif name=="blink":
                d.arc((px-11,py-5,px+11,py+7),5,175,fill=(35,25,20,255),width=3)
            else:
                d.arc((px-10,py-7,px+10,py+8),190,350,fill=(35,25,20,255),width=3)
        im.save(root/"eyes"/(name+".png"),optimize=True)
    mx,my=p(190,151)
    for name in ("closed","open_a","open_o","smile"):
        im=blank(); d=ImageDraw.Draw(im)
        if name=="closed": d.arc((mx-12,my-5,mx+12,my+6),5,175,fill=(65,20,20,255),width=3)
        elif name=="open_a":
            d.ellipse((mx-9,my-12,mx+9,my+14),fill=(75,18,20,255),outline=(45,18,16,255),width=2)
            d.ellipse((mx-5,my+4,mx+5,my+10),fill=(230,110,125,255))
        elif name=="open_o": d.ellipse((mx-8,my-11,mx+8,my+12),fill=(65,16,18,255),outline=(45,18,16,255),width=2)
        else: d.arc((mx-14,my-8,mx+14,my+12),10,170,fill=(65,20,20,255),width=3)
        im.save(root/"mouth"/(name+".png"),optimize=True)
    print("FACE_VARIANTS_GENERATED eyes=3 mouth=4 crop=",meta["bbox_px"])

def package23_step():
    """Package 2-3 build, run here because this CI job publishes rigging/previews/.
    Failures are logged to previews/package23/build.log and do not break Package 1."""
    out=ROOT/"production/assets/characters/rigging/previews/package23"
    out.mkdir(parents=True,exist_ok=True)
    build=str(ROOT/"scripts/package23_build.py")
    blender=["blender","--background","--factory-startup","--python-exit-code","1","--python",build,"--","blender"]
    steps=[[sys.executable,str(ROOT/"scripts/package23_review_maps.py")],[sys.executable,build,"segment"],
           ["sudo","apt-get","update","-qq"],
           ["sudo","apt-get","install","-y","-qq","blender","libegl1","libgl1","libgl1-mesa-dri","python3-opencv","python3-pil"],
           blender,[sys.executable,build,"sheets"]]
    log=[]
    for command in steps:
        run=subprocess.run(command,capture_output=True,text=True)
        log.append(f"$ {' '.join(command[:6])}\nexit={run.returncode}\n{run.stdout[-1500:]}\n{run.stderr[-1500:]}")
        (out/"build.log").write_text("\n".join(log),encoding="utf-8")

if __name__=="__main__":
    main()
    package23_step()
