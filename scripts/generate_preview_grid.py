#!/usr/bin/env python3
"""Generate coordinate-grid previews and optional polygon cut-out layers.

All polygon coordinates use source-image pixels, origin at top-left.
No landmarks or masks are guessed: absent coordinates are reported as pending.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
RIG_ROOT = ROOT / "production/assets/characters/rigging"
ACTORS = ("fyodor", "matroskin", "sharik", "pechkin",
          "fyodor_modern", "matroskin_modern", "sharik_modern", "pechkin_modern")

def load_font(size=12):
    for candidate in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                      "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"):
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()

def validate_polygon(poly, label, width, height):
    if not isinstance(poly, list) or len(poly) < 3:
        raise ValueError(f"{label}: polygon must contain at least 3 [x,y] points")
    points=[]
    for point in poly:
        if (not isinstance(point,list) or len(point)!=2 or
            not all(isinstance(v,(int,float)) for v in point)):
            raise ValueError(f"{label}: invalid polygon point {point!r}")
        x,y=point
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError(f"{label}: point outside source canvas: {point}")
        points.append((int(round(x)),int(round(y))))
    return points

def draw_preview(actor, cfg, out_dir):
    source = ROOT / cfg["source_image"]
    if not source.is_file():
        raise FileNotFoundError(f"{actor}: source image not found: {source}")
    with Image.open(source) as opened:
        base=opened.convert("RGBA")
    width,height=base.size
    canvas=cfg.get("canvas_px",{})
    if canvas.get("width") != width or canvas.get("height") != height:
        raise ValueError(f"{actor}: canvas_px {canvas} does not match source image {width}x{height}")
    overlay=Image.new("RGBA",base.size,(0,0,0,0))
    draw=ImageDraw.Draw(overlay)
    step=int(cfg.get("preview",{}).get("grid_step_px",50))
    if step < 10: raise ValueError(f"{actor}: grid_step_px must be >= 10")
    font=load_font(max(10,min(16,step//4)))
    for x in range(0,width,step):
        draw.line((x,0,x,height),fill=(0,220,255,105),width=1)
        draw.text((x+2,2),str(x),fill=(0,0,0,220),stroke_width=1,stroke_fill=(255,255,255,230),font=font)
    for y in range(0,height,step):
        draw.line((0,y,width,y),fill=(0,220,255,105),width=1)
        draw.text((2,y+2),str(y),fill=(0,0,0,220),stroke_width=1,stroke_fill=(255,255,255,230),font=font)
    pending=[]
    for bone in cfg.get("bones",[]):
        for endpoint in ("head","tail"):
            point=bone.get(endpoint)
            if point is None:
                pending.append(f'{bone.get("name")}:{endpoint}')
                continue
            if (not isinstance(point,list) or len(point)!=2 or
                not all(isinstance(v,(int,float)) and 0<=v<=1 for v in point)):
                raise ValueError(f"{actor}: invalid normalized {endpoint} for {bone.get('name')}")
            x=point[0]*width
            y=point[1]*height
            radius=5 if endpoint == "head" else 3
            if endpoint == "head":
                draw.ellipse((x-radius,y-radius,x+radius,y+radius),fill=(255,35,170,245),outline=(255,255,255,255),width=1)
            else:
                draw.ellipse((x-radius,y-radius,x+radius,y+radius),fill=(0,220,255,245),outline=(0,0,0,230),width=1)
        head=bone.get("head")
        tail=bone.get("tail")
        if head is not None and tail is not None:
            hx,hy=head[0]*width,head[1]*height
            tx,ty=tail[0]*width,tail[1]*height
            draw.line((hx,hy,tx,ty),fill=(255,220,0,185),width=2)
    for part in cfg.get("parts",[]):
        poly=part.get("mask_polygon")
        if poly:
            points=validate_polygon(poly,f'{actor}/{part.get("name")}',width,height)
            draw.line(points+[points[0]],fill=(255,190,0,255),width=3)
            for x,y in points:
                draw.ellipse((x-3,y-3,x+3,y+3),fill=(255,190,0,255))
    label=(f"LANDMARKS PENDING: {len(pending)} endpoints" if pending else "DRAFT LANDMARKS - REVIEW")
    box=draw.textbbox((0,0),label,font=font,stroke_width=1)
    label_w,label_h=box[2]-box[0],box[3]-box[1]
    left=max(4,width-label_w-16)
    draw.rectangle((left,4,left+label_w+12,label_h+14),fill=(70,0,70,220))
    draw.text((left+6,8),label,fill=(255,255,255,255),font=font,stroke_width=1,stroke_fill=(0,0,0,255))
    result=Image.alpha_composite(base,overlay).convert("RGB")
    out_dir.mkdir(parents=True,exist_ok=True)
    target=out_dir/f"{actor}-coordinate-grid.jpg"
    result.save(target,quality=92,optimize=True)
    print(f"PREVIEW {actor}: {width}x{height}; missing_endpoints={len(pending)}; {target.relative_to(ROOT)}")

def generate_cutouts(actor,cfg):
    """Create RGBA parts from authored polygons; optionally inpaint explicit torso holes."""
    import cv2
    import numpy as np
    source_path=ROOT/cfg["source_image"]
    rgba=Image.open(source_path).convert("RGBA")
    width,height=rgba.size
    parts=cfg.get("parts",[])
    if not parts:
        raise ValueError(f"{actor}: no parts configured; refusing to invent segmentation")
    actor_dir=RIG_ROOT/actor
    parts_dir=actor_dir/"parts"
    parts_dir.mkdir(parents=True,exist_ok=True)
    source_np=np.array(rgba)
    inpaint_mask=np.zeros((height,width),dtype=np.uint8)
    for part in parts:
        if "mask_polygon" not in part:
            raise ValueError(f"{actor}/{part.get('name')}: missing mask_polygon")
        points=validate_polygon(part["mask_polygon"],part.get("name","part"),width,height)
        mask=Image.new("L",(width,height),0)
        ImageDraw.Draw(mask).polygon(points,fill=255)
        layer=rgba.copy()
        layer.putalpha(Image.composite(layer.getchannel("A"),Image.new("L",(width,height),0),mask))
        bbox=mask.getbbox()
        if not bbox: raise ValueError(f"{actor}/{part['name']}: empty polygon mask")
        cropped=layer.crop(bbox)
        filename=part.get("file",f'{part["name"]}.png')
        cropped.save(parts_dir/filename,optimize=True)
        if "pivot_px" not in part or not isinstance(part["pivot_px"],list) or len(part["pivot_px"])!=2:
            raise ValueError(f"{actor}/{part.get('name')}: pivot_px [x,y] must be explicitly authored")
        px,py=part["pivot_px"]
        part["pivot_px"]=[float(px-bbox[0]),float(py-bbox[1])]
        part["canvas_pivot_px"]=[float(px),float(py)]
        if part.get("remove_from_torso",False):
            cv2.fillPoly(inpaint_mask,[np.asarray(points,dtype=np.int32)],255)
    if inpaint_mask.any():
        # Never turn the transparent background opaque: inpaint RGB only and preserve source alpha.
        inpaint_mask=cv2.bitwise_and(inpaint_mask,source_np[:,:,3])
        if inpaint_mask.any():
            bgr=cv2.cvtColor(source_np[:,:,:3],cv2.COLOR_RGB2BGR)
            repaired=cv2.inpaint(bgr,inpaint_mask,int(cfg.get("inpaint_radius_px",5)),cv2.INPAINT_TELEA)
            repaired_rgb=cv2.cvtColor(repaired,cv2.COLOR_BGR2RGB)
            repaired_rgba=np.dstack((repaired_rgb,source_np[:,:,3]))
            Image.fromarray(repaired_rgba,mode="RGBA").save(parts_dir/"torso-inpainted.png",optimize=True)
    cfg["status"]="cutout_layers_generated_pending_visual_review"
    (actor_dir/"rig.json").write_text(json.dumps(cfg,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"CUTOUTS {actor}: {len(parts)} polygon layers; inpaint={'yes' if inpaint_mask.any() else 'not configured'}")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--cutouts",action="store_true",help="also generate layers; requires authored polygons and pivots")
    parser.add_argument("--actors",nargs="*",default=list(ACTORS))
    args=parser.parse_args()
    for actor in args.actors:
        if actor not in ACTORS: raise ValueError(f"Unknown actor: {actor}")
        cfg_path=RIG_ROOT/actor/"rig.json"
        cfg=json.loads(cfg_path.read_text(encoding="utf-8"))
        if not cfg.get("source_image"): raise ValueError(f"{actor}: source_image is required")
        draw_preview(actor,cfg,RIG_ROOT/"previews")
        if args.cutouts: generate_cutouts(actor,cfg)
if __name__=="__main__": main()
