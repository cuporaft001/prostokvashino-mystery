#!/usr/bin/env python3
"""Screenplay-driven 2D documentary pipeline: scene extraction, character staging,
location compositing, subtle camera motion, narration timing and final mux.
Run --prepare before Fish Audio; run --assemble after narration-ru.mp3 exists.
"""
from __future__ import annotations
import argparse, json, math, re, subprocess, hashlib
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
import cairosvg

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/"docs/full-documentary-script.md"
LOC=ROOT/"production/assets/locations"
CHARS=ROOT/"production/assets/characters/prepared"
WORK=ROOT/"build/story-film"
STILLS=WORK/"stills"
CLIPS=WORK/"clips"
OUT=ROOT/"build/film"
W,H=1920,1080

CHAR_MAP={
 "Фёдор":("soviet/fyodor.png","modern/fyodor.png"),
 "Матроскин":("soviet/matroskin.png","modern/matroskin.png"),
 "Шарик":("soviet/sharik.png","modern/sharik.png"),
 "Печкин":("soviet/pechkin.png","modern/pechkin.png"),
 "Курочкин":("vasya-kurolesov/kurochkin.png",None),
}
def run(args):
    subprocess.run(args,check=True)

def get_scenes():
    raw=SCRIPT.read_text(encoding="utf-8")
    headings=list(re.finditer(r"(?m)^# (.+)$",raw))
    scenes=list(re.finditer(r"(?m)^### Сцена \d+\. (.+)$",raw))
    result=[]
    for i,m in enumerate(scenes):
        end=scenes[i+1].start() if i+1<len(scenes) else len(raw)
        next_chapter=re.search(r"(?m)^# ",raw[m.end():end])
        if next_chapter: end=m.end()+next_chapter.start()
        block=raw[m.end():end]
        chapter="Пролог"
        for h in headings:
            if h.start()<m.start(): chapter=h.group(1).strip()
            else: break
        voice=[]
        for v in re.finditer(r"\*\*Диктор:\*\*\s*\n(.*?)(?=\n\*\*[^*]+\*\*:|\n### |\n# |\Z)",block,re.S):
            t=re.sub(r"\s+"," ",v.group(1)).strip()
            if t: voice.append(t)
        visual=re.sub(r"\s+"," ",block).strip()
        result.append({"index":i,"chapter":chapter,"title":m.group(1).strip(),
                       "description":visual,"narration":" ".join(voice)})
    if len(result)<10: raise RuntimeError(f"Only {len(result)} scenes parsed; screenplay format changed?")
    return result

def location_for(text):
    t=text.lower()
    if any(x in t for x in ("лес","аномал","чудо-энерг","светящ")): return "anomaly-forest.svg"
    if any(x in t for x in ("почт","велосипед","письм","курочкин")): return "post-office.svg"
    if any(x in t for x in ("дом","комнат","стол","интерьер","фотограф")): return "house-interior.svg"
    if any(x in t for x in ("зим","снег","метел","празд","дед мороз","снегуроч")): return "winter-village.svg"
    return "village-summer.svg"

def character_paths(text):
    t=text.lower(); modern=any(marker in t for marker in ("современная версия", "современный дизайн", "современного печкина", "современного матроскина", "современного шарика", "современного фёдора", "новая версия персонажей", "версия 2018", "перезапуск персонажей"))
    found=[]
    for name,pair in CHAR_MAP.items():
        if name.lower() in t:
            rel=pair[1] if modern and pair[1] else pair[0]
            p=CHARS/rel
            if p.exists(): found.append((name,p))
    if "дед мороз" in t:
        p=CHARS/"special/ded-moroz.png"
        if p.exists(): found.append(("Дед Мороз",p))
    if "снегуроч" in t:
        p=CHARS/"special/snegurochka.png"
        if p.exists(): found.append(("Снегурочка",p))
    return found[:3]

def fit_bg(svg):
    png=cairosvg.svg2png(url=str(svg),output_width=W,output_height=H)
    import io
    return Image.open(io.BytesIO(png)).convert("RGBA")

def compose(scene):
    text=scene["description"]
    bg=fit_bg(LOC/location_for(text))
    # Slightly warm/cool the actual screenplay location, without inventing new architecture.
    if "зим" in text.lower() or "снег" in text.lower():
        tint=Image.new("RGBA",bg.size,(175,205,235,28)); bg=Image.alpha_composite(bg,tint)
    draw=ImageDraw.Draw(bg,"RGBA")
    # Scenario-specific atmospheric effects.
    seed=int(hashlib.sha256(str(scene["index"]).encode()).hexdigest()[:8],16)
    import random
    rng=random.Random(seed)
    if any(x in text.lower() for x in ("энерг","аномал","посох","разлом","светящ")):
        cx,cy=int(W*.52),int(H*.43)
        for radius,alpha in ((230,22),(150,30),(72,45)):
            draw.ellipse((cx-radius,cy-radius,cx+radius,cy+radius),fill=(76,214,220,alpha))
        for _ in range(120):
            x=rng.gauss(cx,210); y=rng.gauss(cy,180); r=rng.choice((2,3,5,7))
            draw.ellipse((x-r,y-r,x+r,y+r),fill=(142,245,239,rng.randint(70,190)))
        for k in range(8):
            x=cx+rng.randint(-250,250); y=cy+rng.randint(-170,170)
            draw.line((cx,cy,x,y),fill=(119,224,225,65),width=2)
    if any(x in text.lower() for x in ("зим","снег","метел","снегуроч","дед мороз")):
        for _ in range(320):
            x=rng.randrange(W); y=rng.randrange(H); r=rng.choice((1,2,3))
            draw.ellipse((x-r,y-r,x+r,y+r),fill=(255,255,255,rng.randint(80,210)))
    # Keep characters on a separate transparent layer so they can move independently of the camera.
    cast_layer=Image.new("RGBA",(W,H),(0,0,0,0))
    cast=character_paths(text)
    for j,(name,path) in enumerate(cast):
        im=Image.open(path).convert("RGBA")
        max_h=int(H*(.56 if len(cast)>1 else .66))
        scale=min(max_h/im.height,620/im.width,1.35)
        im=im.resize((int(im.width*scale),int(im.height*scale)),Image.Resampling.LANCZOS)
        x=int(W*(.17+j*(.66/max(1,len(cast)-1))))-im.width//2 if len(cast)>1 else W//2-im.width//2
        y=H-im.height-38
        shadow=Image.new("RGBA",im.size,(0,0,0,0))
        alpha=im.getchannel("A").filter(ImageFilter.GaussianBlur(16))
        shadow.putalpha(alpha.point(lambda a:int(a*.30)))
        cast_layer.alpha_composite(shadow,(x+18,y+18)); cast_layer.alpha_composite(im,(x,y))
    # Restrained film texture and a dark lower safe area for readable documentary composition.
    overlay=Image.new("RGBA",(W,H),(0,0,0,0)); od=ImageDraw.Draw(overlay)
    od.rectangle((0,H-8,W,H),fill=(14,24,29,100))
    bg=Image.alpha_composite(bg,overlay)
    STILLS.mkdir(parents=True,exist_ok=True)
    base=STILLS/f"{scene['index']:03d}-background.png"
    layer=STILLS/f"{scene['index']:03d}-characters.png"
    preview=STILLS/f"{scene['index']:03d}.png"
    bg.convert("RGB").save(base,quality=95)
    cast_layer.save(layer)
    Image.alpha_composite(bg,cast_layer).convert("RGB").save(preview,quality=95)
    return {"still":str(preview.relative_to(ROOT)),
            "background":str(base.relative_to(ROOT)),
            "cast":str(layer.relative_to(ROOT))}

def prepare():
    scenes=get_scenes()
    narration="\n\n".join(s["narration"] for s in scenes if s["narration"])
    if len(narration)<5000: raise RuntimeError("Extracted narration is unexpectedly short; refusing to build a partial film.")
    (ROOT/"production/narration-ru.txt").write_text(narration+"\n",encoding="utf-8")
    for s in scenes:
        s["location"]=location_for(s["description"])
        s["characters"]=[n for n,_ in character_paths(s["description"])]
        s.update(compose(s))
        s["narration_words"]=len(s["narration"].split())
    WORK.mkdir(parents=True,exist_ok=True)
    (WORK/"scene-manifest.json").write_text(json.dumps({"source":str(SCRIPT.relative_to(ROOT)),"scene_count":len(scenes),"scenes":scenes},ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"Prepared {len(scenes)} screenplay scenes; narration {len(narration.split())} words.")

def assemble():
    audio=ROOT/"build/audio/narration-ru.mp3"
    if not audio.exists(): raise RuntimeError("Fish Audio narration is missing; run the narration stage after visual preparation.")
    scenes=json.loads((WORK/"scene-manifest.json").read_text(encoding="utf-8"))["scenes"]
    presenter_frames = sorted((ROOT/"build/hooded-presenter/frames").glob("frame_*.png"))
    if len(presenter_frames) != 96:
        raise RuntimeError(f"Expected 96 rendered presenter frames, found {len(presenter_frames)}")
    probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","json",str(audio)]))
    total=float(probe["format"]["duration"])
    weights=[max(12,s["narration_words"]) for s in scenes]
    denom=sum(weights)
    CLIPS.mkdir(parents=True,exist_ok=True)
    concat=WORK/"concat.txt"; rows=[]
    for i,s in enumerate(scenes):
        dur=total*weights[i]/denom
        bg=ROOT/s["background"]; cast=ROOT/s["cast"]; dst=CLIPS/f"{i:03d}.mp4"
        # Character layers receive small scene-aware blocking moves, while the background has its own camera drift.
        moving=any(v in s["description"].lower() for v in ("идёт","едет","подходит","проходит","движется","бежит","уходит","появляется","собираются"))
        actor_x="(W-w)/2+sin(t*1.45)*54" if moving else "(W-w)/2+sin(t*0.72)*12"
        actor_y="H-h+sin(t*3.8)*5"
        zoom="min(zoom+0.00012,1.055)" if i%2==0 else "1.045"
        cam_x="iw/2-(iw/zoom/2)" if i%2==0 else "(iw-iw/zoom)*on/999999"
        host_pattern = ROOT / "build/hooded-presenter/frames/frame_%04d.png"
        vf = (
            f"[0:v]scale=2000:1125:force_original_aspect_ratio=increase,crop=2000:1125,"
            f"zoompan=z='{zoom}':x='{cam_x}':y='ih/2-(ih/zoom/2)':d=1:s=1920x1080:fps=24[bg];"
            f"[1:v]format=rgba[fg];[bg][fg]overlay=x='{actor_x}':y='{actor_y}':shortest=1[base];"
            f"[2:v]format=rgba[host];[base][host]overlay=x=1280:y=120:shortest=1,format=yuv420p[v]"
        )
        run(["ffmpeg","-hide_banner","-loglevel","error","-y",
             "-loop","1","-i",str(bg),"-loop","1","-i",str(cast),
             "-framerate","24","-stream_loop","-1","-i",str(host_pattern),
             "-t",f"{dur:.4f}","-filter_complex",vf,"-map","[v]","-r","24",
             "-an","-c:v","libx264","-preset","veryfast","-crf","20",str(dst)])
        rows.append(f"file '{dst.resolve()}'")
    concat.write_text("\n".join(rows)+"\n",encoding="utf-8")
    silent=WORK/"visual-master.mp4"
    run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(concat),"-c","copy","-an",str(silent)])
    OUT.mkdir(parents=True,exist_ok=True)
    final=OUT/"prostokvashino-story-film.mp4"
    run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(silent),"-i",str(audio),"-map","0:v:0","-map","1:a:0","-t",f"{total:.4f}","-c:v","copy","-c:a","aac","-b:a","192k","-ar","48000","-movflags","+faststart",str(final)])
    meta=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration,size:stream=codec_name,codec_type,width,height,r_frame_rate,sample_rate,channels","-of","json",str(final)]))
    (OUT/"film-metadata.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf-8")
    streams=meta.get("streams",[])
    assert any(x.get("codec_type")=="video" and x.get("width")==1920 and x.get("height")==1080 for x in streams)
    assert any(x.get("codec_type")=="audio" for x in streams)
    assert abs(float(meta["format"]["duration"])-total)<2
    print(json.dumps({"status":"passed","scenes":len(scenes),"duration":meta["format"]["duration"],"streams":streams},ensure_ascii=False))

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--prepare",action="store_true")
    ap.add_argument("--assemble",action="store_true")
    args=ap.parse_args()
    if args.prepare: prepare()
    if args.assemble: assemble()
    if not args.prepare and not args.assemble: ap.error("Choose --prepare or --assemble")
