#!/usr/bin/env python3
"""Generate coordinate previews, alpha-clipped cutouts, and checkerboard contact sheets.

All polygon coordinates use source-image pixels, origin at top-left.
No landmarks are guessed: absent coordinates are reported as pending; seam polygons remain explicitly authored.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
RIG_ROOT = ROOT / "production/assets/characters/rigging"
ACTORS = ("fyodor", "matroskin", "sharik", "pechkin",
          "fyodor_modern", "matroskin_modern", "sharik_modern", "pechkin_modern",
          "kurochkin")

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
        region=part.get("alpha_region_px")
        if poly:
            points=validate_polygon(poly,f'{actor}/{part.get("name")}',width,height)
            draw.line(points+[points[0]],fill=(255,190,0,255),width=3)
            for x,y in points:
                draw.ellipse((x-3,y-3,x+3,y+3),fill=(255,190,0,255))
        elif region:
            x0,y0,x1,y1=region
            if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
                raise ValueError(f"{actor}/{part.get('name')}: invalid alpha_region_px {region}")
            import cv2
            import numpy as np
            alpha=np.array(base.getchannel("A"))
            roi=(alpha[y0:y1,x0:x1] > 0).astype("uint8") * 255
            contours,_=cv2.findContours(roi,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
            if not contours:
                raise ValueError(f"{actor}/{part.get('name')}: alpha ROI contains no opaque pixels")
            mask=np.zeros_like(roi)
            cv2.drawContours(mask,contours,-1,255,thickness=cv2.FILLED)
            pad=int(part.get("padding_px",cfg.get("mask_padding_px",5)))
            if pad:
                kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(pad*2+1,pad*2+1))
                mask=cv2.dilate(mask,kernel,iterations=1)
            padded,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
            draw.rectangle((x0,y0,x1,y1),outline=(255,120,0,95),width=1)
            for contour in padded:
                contour=contour.copy()
                contour[:,:,0]+=x0
                contour[:,:,1]+=y0
                pts=[(int(q[0][0]),int(q[0][1])) for q in contour]
                if len(pts)>1:
                    draw.line(pts+[pts[0]],fill=(255,70,0,245),width=2)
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

def alpha_contour_mask(source_alpha, region, padding_px, label):
    """Trace non-transparent pixels inside an authored ROI and dilate the mask."""
    import cv2
    import numpy as np
    x0,y0,x1,y1=map(int,region)
    height,width=source_alpha.shape
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise ValueError(f"{label}: alpha_region_px must be [x0,y0,x1,y1] inside source canvas")
    roi=(source_alpha[y0:y1,x0:x1] > 0).astype("uint8") * 255
    contours,_=cv2.findContours(roi,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        raise ValueError(f"{label}: no non-transparent pixels found in alpha_region_px")
    mask=np.zeros_like(roi)
    cv2.drawContours(mask,contours,-1,255,thickness=cv2.FILLED)
    if padding_px:
        kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(padding_px*2+1,padding_px*2+1))
        mask=cv2.dilate(mask,kernel,iterations=1)
    full=np.zeros((height,width),dtype="uint8")
    full[y0:y1,x0:x1]=mask
    return full

def generate_cutouts(actor,cfg):
    """Create RGBA parts without mutating rig.json; derived geometry goes to manifest.json."""
    import cv2
    import numpy as np
    rgba=Image.open(ROOT/cfg["source_image"]).convert("RGBA")
    width,height=rgba.size
    parts=cfg.get("parts",[])
    if not parts:
        raise ValueError(f"{actor}: no parts configured; refusing to invent segmentation")
    parts_dir=RIG_ROOT/actor/"parts"
    parts_dir.mkdir(parents=True,exist_ok=True)
    source_np=np.array(rgba)
    inpaint_mask=np.zeros((height,width),dtype=np.uint8)
    torso_mask_np=None
    torso_bbox=None
    default_padding=int(cfg.get("mask_padding_px",5))
    if not 0 <= default_padding <= 32:
        raise ValueError(f"{actor}: mask_padding_px must be between 0 and 32")
    manifest_parts=[]
    for part in parts:
        label=f'{actor}/{part.get("name")}'
        if "mask_polygon" in part:
            # A hand-authored seam polygon is authoritative: clip source alpha directly.
            # Its own bounding box defines the crop; padding must not expand the seam.
            points=validate_polygon(part["mask_polygon"],label,width,height)
            pxs=[p[0] for p in points]
            pys=[p[1] for p in points]
            x0=max(0,min(pxs)); y0=max(0,min(pys))
            x1=min(width,max(pxs)+1); y1=min(height,max(pys)+1)
            if x0>=x1 or y0>=y1:
                raise ValueError(f"{label}: polygon has an empty bounding box")
            poly_mask=Image.new("L",(width,height),0)
            ImageDraw.Draw(poly_mask).polygon(points,fill=255)
            mask_np=cv2.bitwise_and(source_np[:,:,3],np.array(poly_mask))
            mode="source_alpha_and_polygon_no_padding"
        elif "alpha_region_px" in part:
            mask_np=alpha_contour_mask(source_np[:,:,3],part["alpha_region_px"],int(part.get("padding_px",default_padding)),label)
            mode="alpha_roi"
        else:
            mask_np=source_np[:,:,3].copy()
            mode="source_alpha"
        # Rounded joint overlap keeps neighbouring sprites connected while the
        # torso remains a continuous backing plate. Never alter source alpha.
        source_pivot=part.get("source_pivot_px",part.get("canvas_pivot_px",part.get("pivot_px")))
        joint_overlap=int(part.get("joint_overlap_px",cfg.get("joint_overlap_px",12)))
        if part.get("name") != "torso" and part.get("name") != "head" and joint_overlap > 0:
            if not isinstance(source_pivot,list) or len(source_pivot)!=2:
                raise ValueError(f"{label}: joint overlap requires an authored source pivot")
            jx,jy=map(lambda v:int(round(v)),source_pivot)
            if not (0 <= jx < width and 0 <= jy < height):
                raise ValueError(f"{label}: joint pivot outside source canvas: {source_pivot}")
            joint=np.zeros((height,width),dtype=np.uint8)
            cv2.circle(joint,(jx,jy),joint_overlap,255,thickness=cv2.FILLED,lineType=cv2.LINE_AA)
            joint=cv2.bitwise_and(joint,source_np[:,:,3])
            mask_np=cv2.bitwise_or(mask_np,joint)
        if not np.any(mask_np):
            raise ValueError(f"{label}: alpha AND polygon produced an empty mask")
        if part.get("name") == "torso":
            torso_mask_np=mask_np.copy()
            torso_bbox=Image.fromarray(mask_np).getbbox()
        bbox=Image.fromarray(mask_np).getbbox()
        if not bbox:
            raise ValueError(f"{label}: empty mask")
        source_pivot=part.get("source_pivot_px",part.get("canvas_pivot_px",part.get("pivot_px")) )
        if not isinstance(source_pivot,list) or len(source_pivot)!=2 or not all(isinstance(v,(int,float)) for v in source_pivot):
            raise ValueError(f"{label}: source pivot_px [x,y] must be explicitly authored in source-image pixels")
        px,py=source_pivot
        if not (bbox[0] <= px <= bbox[2] and bbox[1] <= py <= bbox[3]):
            raise ValueError(f"{label}: source pivot {source_pivot} falls outside cutout bbox {bbox}")
        filename=part.get("file",f'{part["name"]}.png')
        layer=rgba.copy()
        layer.putalpha(Image.composite(layer.getchannel("A"),Image.new("L",(width,height),0),Image.fromarray(mask_np)))
        layer.crop(bbox).save(parts_dir/filename,optimize=True)
        if part.get("remove_from_torso",False):
            inpaint_mask=cv2.bitwise_or(inpaint_mask,mask_np)
        manifest_parts.append({
            "name":part["name"],"file":filename,"bone":part["bone"],
            "bbox_px":list(bbox),"canvas_pivot_px":[float(px),float(py)],
            "pivot_px":[float(px-bbox[0]),float(py-bbox[1])],
            "depth":float(part.get("depth",0.0)),"mask_generation":mode,
            "opaque_pixels":int(np.count_nonzero(mask_np))
        })
    if torso_mask_np is None or torso_bbox is None:
        raise ValueError(f"{actor}: torso part mask is required for overlap-only inpaint")
    # Erase only limb pixels that overlap the torso cutout.
    inpaint_mask=cv2.bitwise_and(inpaint_mask,torso_mask_np)
    inpaint_mask=cv2.bitwise_and(inpaint_mask,source_np[:,:,3])
    inpaint_info={"enabled":bool(inpaint_mask.any()),"masked_source_pixels":int(np.count_nonzero(inpaint_mask)),
                  "scope":"limb-mask AND torso-mask AND source-alpha"}
    if inpaint_mask.any():
        bgr=cv2.cvtColor(source_np[:,:,:3],cv2.COLOR_RGB2BGR)
        repaired=cv2.inpaint(bgr,inpaint_mask,int(cfg.get("inpaint_radius_px",5)),cv2.INPAINT_TELEA)
        repaired_rgb=cv2.cvtColor(repaired,cv2.COLOR_BGR2RGB)
        torso_rgba=np.dstack((repaired_rgb,torso_mask_np))
        Image.fromarray(torso_rgba,mode="RGBA").crop(torso_bbox).save(parts_dir/"torso-inpainted.png",optimize=True)
        inpaint_info["output"]="torso-inpainted.png"

    manifest={"actor":actor,"source_image":cfg["source_image"],"canvas_px":[width,height],
              "coordinate_source":"rig.json (read-only; all derived crop/pivot values live here)",
              "parts":manifest_parts,"inpaint":inpaint_info}
    (parts_dir/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"CUTOUTS {actor}: {len(parts)} layers; manifest written; inpaint={'yes' if inpaint_info['enabled'] else 'not configured'}")

def make_contact_sheet(actor, cfg, out_dir):
    """Render generated RGBA layers separately on checkerboard, with depth labels."""
    parts_dir=RIG_ROOT/actor/"parts"
    parts=cfg.get("parts",[])
    if not parts or any(not (parts_dir/p.get("file",f'{p["name"]}.png')).is_file() for p in parts):
        raise FileNotFoundError(f"{actor}: contact sheet requires every generated part PNG")
    cell_w,cell_h=320,300
    cols=4
    rows=max(1,(len(parts)+cols-1)//cols)
    sheet=Image.new("RGB",(cols*cell_w,rows*cell_h),(238,238,238))
    draw=ImageDraw.Draw(sheet)
    font=load_font(16)
    for index,part in enumerate(parts):
        path = (parts_dir / "torso-inpainted.png") if part["name"] == "torso" and (parts_dir / "torso-inpainted.png").is_file() else (parts_dir / (part.get("file") or (part["name"] + ".png")))
        with Image.open(path) as opened:
            layer=opened.convert("RGBA")
        x0=(index%cols)*cell_w
        y0=(index//cols)*cell_h
        # Checkerboard makes accidental opaque/background pixels obvious.
        tile=Image.new("RGBA",layer.size,(0,0,0,0))
        td=ImageDraw.Draw(tile)
        step=16
        for yy in range(0,layer.height,step):
            for xx in range(0,layer.width,step):
                if ((xx//step)+(yy//step))%2==0:
                    td.rectangle((xx,yy,xx+step-1,yy+step-1),fill=(205,205,205,255))
                else:
                    td.rectangle((xx,yy,xx+step-1,yy+step-1),fill=(245,245,245,255))
        tile.alpha_composite(layer)
        tile.thumbnail((cell_w-24,cell_h-54),Image.Resampling.LANCZOS)
        px=x0+(cell_w-tile.width)//2
        py=y0+8+(cell_h-54-tile.height)//2
        sheet.paste(tile.convert("RGB"),(px,py))
        depth=float(part.get("depth",0.0))
        draw.text((x0+10,y0+cell_h-38),f'{part["name"]} | depth {depth:+.3f}',fill=(15,15,15),font=font)
    out_dir.mkdir(parents=True,exist_ok=True)
    target=out_dir/f"{actor}-cutout-contact-sheet.jpg"
    sheet.save(target,quality=94,optimize=True)
    print(f"CONTACT_SHEET {actor}: {len(parts)} layers; {target.relative_to(ROOT)}")


def make_joint_detail_sheet(actor, cfg, out_dir):
    """4x4 atlas of pivot neighbourhoods with labelled 10-source-pixel grid."""
    source=ROOT/cfg["source_image"]
    with Image.open(source) as opened:
        base=opened.convert("RGBA")
    width,height=base.size
    parts=cfg.get("parts",[])
    if not parts:
        return
    cell_w,cell_h=320,320
    sheet=Image.new("RGB",(4*cell_w,4*cell_h),(238,238,238))
    draw=ImageDraw.Draw(sheet)
    title_font=load_font(13)
    tick_font=load_font(9)
    half=45
    zoom_scale=2
    display=180
    for index,part in enumerate(parts[:16]):
        pivot=part.get("pivot_px")
        if not isinstance(pivot,list) or len(pivot)!=2:
            raise ValueError(f"{actor}/{part.get('name')}: pivot_px required")
        cx,cy=map(lambda v:int(round(v)),pivot)
        left=max(0,min(width-2*half,cx-half))
        top=max(0,min(height-2*half,cy-half))
        crop=base.crop((left,top,left+90,top+90)).convert("RGBA")
        zoom=crop.resize((display,display),Image.Resampling.NEAREST)
        overlay=Image.new("RGBA",zoom.size,(0,0,0,0))
        od=ImageDraw.Draw(overlay)
        for q in range(0,display+1,20):
            od.line((q,0,q,display),fill=(0,190,255,190),width=1)
            od.line((0,q,display,q),fill=(0,190,255,190),width=1)
            if q<display:
                od.text((q+1,1),str(left+q//zoom_scale),font=tick_font,fill=(0,0,0,255),stroke_width=1,stroke_fill=(255,255,255,230))
                od.text((1,q+1),str(top+q//zoom_scale),font=tick_font,fill=(0,0,0,255),stroke_width=1,stroke_fill=(255,255,255,230))
        ox=(cx-left)*zoom_scale
        oy=(cy-top)*zoom_scale
        od.line((ox-9,oy,ox+9,oy),fill=(255,0,170,255),width=2)
        od.line((ox,oy-9,ox,oy+9),fill=(255,0,170,255),width=2)
        od.ellipse((ox-4,oy-4,ox+4,oy+4),fill=(255,0,170,255),outline=(255,255,255,255))
        poly=part.get("mask_polygon")
        if poly:
            pts=[((int(round(x))-left)*zoom_scale,(int(round(y))-top)*zoom_scale) for x,y in validate_polygon(poly,f"{actor}/{part.get('name')}",width,height)]
            od.line(pts+[pts[0]],fill=(255,190,0,255),width=3)
        zoom=Image.alpha_composite(zoom,overlay).convert("RGB")
        x0=(index%4)*cell_w
        y0=(index//4)*cell_h
        sheet.paste(zoom,(x0+70,y0+10))
        draw.text((x0+8,y0+208),f'{part["name"]} | pivot ({cx},{cy})',fill=(10,10,10),font=title_font)
        draw.text((x0+8,y0+230),f'depth {float(part.get("depth",0)):+.3f} | window x={left}..{left+90}',fill=(30,30,30),font=tick_font)
        draw.text((x0+8,y0+246),f'window y={top}..{top+90} | grid step 10 source px',fill=(30,30,30),font=tick_font)
        draw.text((x0+8,y0+268),'Pink = pivot | Cyan = 10 px grid | Orange = seam polygon',fill=(40,40,40),font=tick_font)
    out_dir.mkdir(parents=True,exist_ok=True)
    target=out_dir/f"{actor}-joint-detail-grid.jpg"
    sheet.save(target,quality=95,optimize=True)
    print(f"JOINT_GRID {actor}: {min(16,len(parts))} pivot windows; {target.relative_to(ROOT)}")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--cutouts",action="store_true",help="also generate layers; requires authored masks and pivots")
    parser.add_argument("--contact-sheet",action="store_true",help="create a 4x4 checkerboard sheet from existing/generated PNG layers")
    parser.add_argument("--actors",nargs="*",default=list(ACTORS))
    args=parser.parse_args()
    for actor in args.actors:
        if actor not in ACTORS: raise ValueError(f"Unknown actor: {actor}")
        cfg_path=RIG_ROOT/actor/"rig.json"
        cfg=json.loads(cfg_path.read_text(encoding="utf-8"))
        if not cfg.get("source_image"): raise ValueError(f"{actor}: source_image is required")
        draw_preview(actor,cfg,RIG_ROOT/"previews")
        make_joint_detail_sheet(actor,cfg,RIG_ROOT/"previews")
        if args.cutouts:
            generate_cutouts(actor,cfg)
            cfg=json.loads(cfg_path.read_text(encoding="utf-8"))
        if args.contact_sheet or args.cutouts:
            make_contact_sheet(actor,cfg,RIG_ROOT/"previews")
if __name__=="__main__": main()
