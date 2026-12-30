#!/usr/bin/env python3
"""Screenplay-driven film renderer using Blender-built 3D sets and the narrator's studio."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "docs" / "full-documentary-script.md"
ROOM_SCRIPT = ROOT / "docs" / "narrator-room-script.md"
LOCATIONS = ROOT / "build" / "3d-locations"
CHARS = ROOT / "production" / "assets" / "characters" / "prepared"
WORK = ROOT / "build" / "story-film"
STILLS = WORK / "stills"
CLIPS = WORK / "clips"
OUT = ROOT / "build" / "film"
W, H = 1920, 1080

CHAR_MAP = {
    "Фёдор": ("soviet/fyodor.png", "modern/fyodor.png"),
    "Матроскин": ("soviet/matroskin.png", "modern/matroskin.png"),
    "Шарик": ("soviet/sharik.png", "modern/sharik.png"),
    "Печкин": ("soviet/pechkin.png", "modern/pechkin.png"),
    "Курочкин": ("vasya-kurolesov/kurochkin.png", None),
}

def run(args):
    subprocess.run(args, check=True)

def parse_room_beats():
    raw = ROOM_SCRIPT.read_text(encoding="utf-8")
    matches = list(re.finditer(r"(?m)^## (.+)$", raw))
    beats = {}
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
        block = raw[match.end():end]
        speech = re.search(r"(?m)^\*\*Речь:\*\*\s*\n(.*?)(?=^\*\*|^## |\Z)", block, re.S)
        if not speech:
            raise RuntimeError(f"Room narration missing for chapter: {match.group(1)}")
        text = re.sub(r"\s+", " ", speech.group(1)).strip()
        if len(text.split()) < 50:
            raise RuntimeError(f"Room narration is too short for chapter: {match.group(1)}")
        beats[match.group(1).strip()] = text
    if len(beats) != 13:
        raise RuntimeError(f"Expected 13 narrator room beats, found {len(beats)}")
    return beats

def get_scenes():
    raw = SCRIPT.read_text(encoding="utf-8")
    headings = list(re.finditer(r"(?m)^# (.+)$", raw))
    matches = list(re.finditer(r"(?m)^### Сцена \d+\. (.+)$", raw))
    result = []
    used_chapters = set()
    beats = parse_room_beats()
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
        next_chapter = re.search(r"(?m)^# ", raw[match.end():end])
        if next_chapter:
            end = match.end() + next_chapter.start()
        block = raw[match.end():end]
        chapter = "Пролог"
        for heading in headings:
            if heading.start() < match.start():
                chapter = heading.group(1).strip()
            else:
                break
        voice = []
        for v in re.finditer(r"\*\*Диктор:\*\*\s*\n(.*?)(?=\n\*\*[^*]+\*\*:|\n### |\n# |\Z)", block, re.S):
            text = re.sub(r"\s+", " ", v.group(1)).strip()
            if text:
                voice.append(text)
        narration = " ".join(voice)
        presenter_line = beats.get(chapter, "") if chapter not in used_chapters else ""
        if presenter_line:
            used_chapters.add(chapter)
            narration = f"{presenter_line} {narration}".strip()
        if not narration:
            raise RuntimeError(f"Scene has no narrator text: {match.group(1).strip()}")
        result.append({
            "index": i,
            "chapter": chapter,
            "title": match.group(1).strip(),
            "description": re.sub(r"\s+", " ", block).strip(),
            "narration": narration,
            "presenter_room_line": presenter_line,
            "presenter_room": bool(presenter_line),
        })
    if len(result) < 10:
        raise RuntimeError(f"Only {len(result)} scenes parsed; screenplay format changed?")
    if len(used_chapters) != 13:
        missing = sorted(set(beats) - used_chapters)
        raise RuntimeError(f"Some narrator room chapters were not linked to scenes: {missing}")
    return result

def location_for(scene):
    t = (scene["chapter"] + " " + scene["title"] + " " + scene["description"]).lower()
    if any(x in t for x in ("мультивселен", "параллельн", "альтернативный фёдор", "разделение миров", "временная петля")):
        return "multiverse_hall"
    if any(x in t for x in ("архив расследования", "доска расследования", "карта аномалий", "дело №", "уровень a", "уровень b", "уровень c", "доказательств")):
        return "evidence_archive"
    if any(x in t for x in ("посох", "накоплен", "аккумулятор", "предмета")):
        return "artifact_chamber"
    if any(x in t for x in ("почт", "велосипед", "письм", "курочкин", "пост-офис")):
        return "post_office"
    if any(x in t for x in ("лес", "энерги", "аномал", "светящ", "снегурочк")):
        return "anomaly_forest"
    if any(x in t for x in ("дом", "комнат", "пустой дом", "семья", "фотограф", "кухн")):
        return "house_interior"
    if any(x in t for x in ("зим", "снег", "метел", "дед мороз", "празд")):
        return "village_winter"
    return "village_summer"

def character_paths(text):
    t = text.lower()
    modern = any(marker in t for marker in (
        "современная версия", "современный дизайн", "современного печкина",
        "современного матроскина", "современного шарика", "современного фёдора",
        "новая версия персонажей", "версия 2018", "перезапуск персонажей"
    ))
    found = []
    for name, pair in CHAR_MAP.items():
        if name.lower() in t:
            rel = pair[1] if modern and pair[1] else pair[0]
            path = CHARS / rel
            if path.exists():
                found.append((name, path))
    if "дед мороз" in t:
        path = CHARS / "special" / "ded-moroz.png"
        if path.exists():
            found.append(("Дед Мороз", path))
    if "снегуроч" in t:
        path = CHARS / "special" / "snegurochka.png"
        if path.exists():
            found.append(("Снегурочка", path))
    return found[:3]

def compose(scene):
    location = scene["location"]
    source = LOCATIONS / f"{location}.png"
    if not source.is_file():
        raise RuntimeError(f"Missing Blender-rendered 3D location: {source}")
    bg = Image.open(source).convert("RGBA")
    if bg.size != (W, H):
        bg = bg.resize((W, H), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(bg, "RGBA")
    seed = int(hashlib.sha256(str(scene["index"]).encode()).hexdigest()[:8], 16)
    rng = random.Random(seed)
    text = scene["description"].lower()
    if any(x in text for x in ("энерги", "аномал", "посох", "разлом", "светящ")):
        cx, cy = int(W * .52), int(H * .43)
        for radius, alpha in ((230, 18), (150, 25), (72, 38)):
            draw.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), fill=(76,214,220,alpha))
        for _ in range(100):
            x, y = rng.gauss(cx, 210), rng.gauss(cy, 180)
            r = rng.choice((2,3,5,7))
            draw.ellipse((x-r,y-r,x+r,y+r), fill=(142,245,239,rng.randint(65,180)))
    if any(x in text for x in ("зим", "снег", "метел", "снегуроч", "дед мороз")):
        for _ in range(220):
            x, y = rng.randrange(W), rng.randrange(H)
            r = rng.choice((1,2,3))
            draw.ellipse((x-r,y-r,x+r,y+r), fill=(255,255,255,rng.randint(80,190)))
    cast_layer = Image.new("RGBA", (W,H), (0,0,0,0))
    cast = character_paths(scene["description"])
    for j, (name, path) in enumerate(cast):
        im = Image.open(path).convert("RGBA")
        # Remove transparent margins before sizing so the visible character, not its canvas, fills the frame.
        alpha = im.getchannel("A")
        bbox = alpha.point(lambda value: 255 if value > 18 else 0).getbbox()
        if bbox:
            im = im.crop(bbox)
        max_h = int(H * (.64 if len(cast) > 1 else .76))
        scale = min(max_h / im.height, 720 / im.width, 1.55)
        im = im.resize((int(im.width*scale), int(im.height*scale)), Image.Resampling.LANCZOS)
        x = int(W * (.17 + j * (.66 / max(1,len(cast)-1)))) - im.width//2 if len(cast)>1 else W//2 - im.width//2
        y = H - im.height - 38
        alpha = im.getchannel("A").filter(ImageFilter.GaussianBlur(16))
        shadow = Image.new("RGBA", im.size, (0,0,0,0))
        shadow.putalpha(alpha.point(lambda a: int(a*.28)))
        cast_layer.alpha_composite(shadow, (x+16,y+16))
        cast_layer.alpha_composite(im, (x,y))
    overlay = Image.new("RGBA", (W,H), (0,0,0,0))
    ImageDraw.Draw(overlay).rectangle((0,H-8,W,H), fill=(14,24,29,100))
    bg = Image.alpha_composite(bg, overlay)
    STILLS.mkdir(parents=True, exist_ok=True)
    base = STILLS / f"{scene['index']:03d}-background.png"
    layer = STILLS / f"{scene['index']:03d}-characters.png"
    preview = STILLS / f"{scene['index']:03d}.png"
    bg.save(base)
    cast_layer.save(layer)
    Image.alpha_composite(bg, cast_layer).convert("RGB").save(preview, quality=95)
    return {
        "still": str(preview.relative_to(ROOT)),
        "background": str(base.relative_to(ROOT)),
        "cast": str(layer.relative_to(ROOT)),
        "location_render": str(source.relative_to(ROOT)),
    }

def prepare():
    required = [
        "narrator_room", "village_summer", "village_winter", "house_interior",
        "post_office", "anomaly_forest", "artifact_chamber", "multiverse_hall",
        "evidence_archive"
    ]
    for key in required:
        if not (LOCATIONS / f"{key}.png").is_file():
            raise RuntimeError(f"3D location not rendered before film preparation: {key}")
    scenes = get_scenes()
    narration = "\n\n".join(s["narration"] for s in scenes)
    words = len(narration.split())
    if words < 1950:
        raise RuntimeError(f"Narration is too short after combining the main documentary and 13 narrator-room beats: {words} words (minimum 1950)")
    (ROOT / "production" / "narration-ru.txt").write_text(narration + "\n", encoding="utf-8")
    for scene in scenes:
        scene["location"] = location_for(scene)
        scene["characters"] = [name for name, _ in character_paths(scene["description"])]
        scene.update(compose(scene))
        scene["narration_words"] = len(scene["narration"].split())
    WORK.mkdir(parents=True, exist_ok=True)
    manifest = {
        "source": str(SCRIPT.relative_to(ROOT)),
        "narrator_room_script": str(ROOM_SCRIPT.relative_to(ROOT)),
        "scene_count": len(scenes),
        "narration_word_count": words,
        "presenter_room_cutins": sum(1 for s in scenes if s["presenter_room"]),
        "render_pipeline": "Blender 3D environments + original character layers",
        "scenes": scenes,
    }
    (WORK / "scene-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "status": "prepared", "scenes": len(scenes), "narration_words": words,
        "presenter_room_cutins": manifest["presenter_room_cutins"],
        "locations": sorted({s["location"] for s in scenes})
    }, ensure_ascii=False))

def render_location_clip(background, presenter_pattern, destination, duration, seed):
    zoom = "min(zoom+0.00006,1.035)"
    cam_x = "iw/2-(iw/zoom/2)" if seed % 2 == 0 else "(iw-iw/zoom)*on/999999"
    vf = (
        f"[0:v]scale=2000:1125:force_original_aspect_ratio=increase,crop=2000:1125,"
        f"zoompan=z='{zoom}':x='{cam_x}':y='ih/2-(ih/zoom/2)':d=1:s=1920x1080:fps=24[bg];"
        f"[1:v]format=rgba[fg];[bg][fg]overlay=x='(W-w)/2+sin(t*0.72)*28':"
        f"y='H-h+sin(t*2.9)*4':shortest=1:alpha=straight,format=yuv420p[v]"
    )
    run([
        "ffmpeg","-hide_banner","-loglevel","error","-y",
        "-loop","1","-framerate","24","-i",str(background),
        "-loop","1","-framerate","24","-i",str(presenter_pattern),
        "-t",f"{duration:.4f}","-filter_complex",vf,
        "-map","[v]","-r","24","-an","-c:v","libx264","-preset","veryfast","-crf","20",str(destination)
    ])

def render_studio_clip(background, presenter_pattern, destination, duration, seed):
    zoom = "min(zoom+0.00004,1.025)"
    cam_x = "iw/2-(iw/zoom/2)" if seed % 2 == 0 else "(iw-iw/zoom)*on/999999"
    vf = (
        f"[0:v]scale=2000:1125:force_original_aspect_ratio=increase,crop=2000:1125,"
        f"zoompan=z='{zoom}':x='{cam_x}':y='ih/2-(ih/zoom/2)':d=1:s=1920x1080:fps=24[bg];"
        f"[1:v]format=rgba,scale=720:1080[host];"
        f"[bg][host]overlay=x=1200:y=0:shortest=1,format=yuv420p[v]"
    )
    run([
        "ffmpeg","-hide_banner","-loglevel","error","-y",
        "-loop","1","-framerate","24","-i",str(background),
        "-framerate","24","-stream_loop","-1","-i",str(presenter_pattern),
        "-t",f"{duration:.4f}","-filter_complex",vf,
        "-map","[v]","-r","24","-an","-c:v","libx264","-preset","veryfast","-crf","20",str(destination)
    ])

def assemble():
    audio = ROOT / "build" / "audio" / "narration-ru.mp3"
    if not audio.is_file():
        raise RuntimeError("Fish Audio narration is missing; run the narration stage after visual preparation.")
    manifest = json.loads((WORK / "scene-manifest.json").read_text(encoding="utf-8"))
    scenes = manifest["scenes"]
    presenter_frames = sorted((ROOT / "build" / "hooded-presenter" / "frames").glob("frame_*.png"))
    if len(presenter_frames) != 96:
        raise RuntimeError(f"Expected 96 rendered presenter frames, found {len(presenter_frames)}")
    presenter_pattern = ROOT / "build" / "hooded-presenter" / "frames" / "frame_%04d.png"
    studio_background = LOCATIONS / "narrator_room.png"
    if not studio_background.is_file():
        raise RuntimeError("The 3D narrator room was not rendered.")
    probe = json.loads(subprocess.check_output([
        "ffprobe","-v","error","-show_entries","format=duration","-of","json",str(audio)
    ]))
    total = float(probe["format"]["duration"])
    weights = [max(12, s["narration_words"]) for s in scenes]
    denominator = sum(weights)
    CLIPS.mkdir(parents=True, exist_ok=True)
    concat_rows = []
    studio_count = 0
    for i, scene in enumerate(scenes):
        scene_duration = total * weights[i] / denominator
        room = ROOT / scene["background"]
        cast = ROOT / scene["cast"]
        if scene.get("presenter_room"):
            studio_duration = min(22.0, max(10.0, scene_duration * .34))
            studio_path = CLIPS / f"{i:03d}-studio.mp4"
            render_studio_clip(studio_background, presenter_pattern, studio_path, studio_duration, i)
            concat_rows.append(f"file '{studio_path.resolve()}'")
            studio_count += 1
            scene_duration -= studio_duration
        destination = CLIPS / f"{i:03d}.mp4"
        render_location_clip(room, cast, destination, scene_duration, i)
        concat_rows.append(f"file '{destination.resolve()}'")
    concat_file = WORK / "concat.txt"
    concat_file.write_text("\n".join(concat_rows) + "\n", encoding="utf-8")
    silent = WORK / "visual-master.mp4"
    run([
        "ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0",
        "-i",str(concat_file),"-c","copy","-an",str(silent)
    ])
    OUT.mkdir(parents=True, exist_ok=True)
    final = OUT / "prostokvashino-story-film.mp4"
    run([
        "ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(silent),"-i",str(audio),
        "-map","0:v:0","-map","1:a:0","-t",f"{total:.4f}",
        "-c:v","copy","-c:a","aac","-b:a","192k","-ar","48000",
        "-movflags","+faststart",str(final)
    ])
    meta = json.loads(subprocess.check_output([
        "ffprobe","-v","error","-show_entries",
        "format=duration,size:stream=codec_name,codec_type,width,height,r_frame_rate,sample_rate,channels",
        "-of","json",str(final)
    ]))
    (OUT / "film-metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    streams = meta.get("streams", [])
    assert any(x.get("codec_type") == "video" and x.get("width") == W and x.get("height") == H for x in streams)
    assert any(x.get("codec_type") == "audio" for x in streams)
    assert abs(float(meta["format"]["duration"]) - total) < 2
    print(json.dumps({
        "status":"passed","scenes":len(scenes),"presenter_room_cutins":studio_count,
        "duration":meta["format"]["duration"],"streams":streams
    }, ensure_ascii=False))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--assemble", action="store_true")
    args = parser.parse_args()
    if args.prepare:
        prepare()
    if args.assemble:
        assemble()
    if not args.prepare and not args.assemble:
        parser.error("Choose --prepare or --assemble")
