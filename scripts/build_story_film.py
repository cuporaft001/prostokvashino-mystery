#!/usr/bin/env python3
"""Screenplay-driven film renderer using Blender-built 3D sets and the narrator's studio."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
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
FPS = 24
RIG_RENDER_FPS = 12
RIG_RENDER_WORKERS = 2
RIG_RENDER_ENGINE = "BLENDER_EEVEE"
RIG_RENDER_VERSION = "eevee-low-samples-v2"
RIG_RENDER_BUDGET_SECONDS = 5.25 * 60 * 60
FRAME_END = 96

CHAR_MAP = {
    "Фёдор": ("fyodor", "fyodor_modern"),
    "Матроскин": ("matroskin", "matroskin_modern"),
    "Шарик": ("sharik", "sharik_modern"),
    "Печкин": ("pechkin", "pechkin_modern"),
    "Курочкин": ("kurochkin", None),
}

# Original project rigs. Package-23 layered cut-out rigs are preferred where available;
# legacy cut-out rigs are retained for Soviet Fyodor and Matroskin.
RIG_FILES = {
    "ded_moroz": "production/actor-rigs/ded_moroz/package23_cutout/rig.blend",
    "fyodor": "production/actor-rigs/fyodor/fyodor_cutout_rig.blend",
    "fyodor_modern": "production/actor-rigs/fyodor_modern/fyodor_modern_cutout_rig.blend",
    "kurochkin": "production/actor-rigs/kurochkin/package23_cutout/rig.blend",
    "matroskin": "production/actor-rigs/matroskin/matroskin_cutout_rig.blend",
    "matroskin_modern": "production/actor-rigs/matroskin_modern/package23_cutout/rig.blend",
    "pechkin": "production/actor-rigs/pechkin/package23_cutout/rig.blend",
    "pechkin_modern": "production/actor-rigs/pechkin_modern/package23_cutout/rig.blend",
    "sharik": "production/actor-rigs/sharik/package23_cutout/rig.blend",
    "sharik_modern": "production/actor-rigs/sharik_modern/package23_cutout/rig.blend",
    "snegurochka": "production/actor-rigs/snegurochka/package23_cutout/rig.blend",
}

RIGGED_CHARACTERS = ROOT / "build" / "rigged-characters"
ACTOR_RENDER_SCRIPT = ROOT / "scripts" / "render_rigged_character.py"
DIALOGUE_CONFIG = ROOT / "production" / "character-dialogue.json"
LIPSYNC_TOOL = ROOT / "scripts" / "generate_lipsync.py"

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
        text = "\n".join(
            re.sub(r"[ \t]+", " ", line).strip()
            for line in speech.group(1).splitlines()
        ).strip()
        text = re.sub(r"\n{3,}", "\n\n", text)
        if len(text.split()) < 50:
            raise RuntimeError(f"Room narration is too short for chapter: {match.group(1)}")
        beats[match.group(1).strip()] = text
    if len(beats) != 13:
        raise RuntimeError(f"Expected 13 narrator room beats, found {len(beats)}")
    return beats

def load_character_dialogue():
    if not DIALOGUE_CONFIG.is_file():
        raise RuntimeError(f"Character dialogue plan is missing: {DIALOGUE_CONFIG}")
    payload = json.loads(DIALOGUE_CONFIG.read_text(encoding="utf-8"))
    result = {}
    for scene_data in payload.get("scenes", []):
        index = int(scene_data["scene_index"])
        if index in result:
            raise RuntimeError(f"Character dialogue repeats scene index {index}")
        lines = scene_data.get("lines", [])
        if not lines:
            raise RuntimeError(f"Character dialogue scene {index} has no lines")
        for line_number, line in enumerate(lines):
            actor_id = line.get("actor_id")
            if actor_id not in RIG_FILES:
                raise RuntimeError(f"Dialogue scene {index}, line {line_number}: unknown rig {actor_id}")
            if not line.get("voice_role") or not line.get("text", "").strip():
                raise RuntimeError(f"Dialogue scene {index}, line {line_number}: missing voice role or text")
            line.setdefault("emotion", "neutral")
            line.setdefault("action", "listen")
        result[index] = lines
    return result

def get_scenes():
    raw = SCRIPT.read_text(encoding="utf-8")
    headings = list(re.finditer(r"(?m)^# (.+)$", raw))
    matches = list(re.finditer(r"(?m)^### Сцена \d+\. (.+)$", raw))
    result = []
    used_chapters = set()
    beats = parse_room_beats()
    dialogue_by_scene = load_character_dialogue()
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
        for v in re.finditer(r"\*\*Диктор:\*\*\s*\n(.*?)(?=\n\*\*[^*]+:\*\*|\n### |\n# |\Z)", block, re.S):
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
            "main_narration": " ".join(voice),
            "presenter_room_line": presenter_line,
            "presenter_room": bool(presenter_line),
            "dialogue": dialogue_by_scene.get(i, []),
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
    """Return (display name, rig id), never a baked full-character PNG."""
    t = text.lower()
    modern = any(marker in t for marker in (
        "современная версия", "современный дизайн", "современного печкина",
        "современного матроскина", "современного шарика", "современного фёдора",
        "новая версия персонажей", "версия 2018", "перезапуск персонажей"
    ))
    found = []
    for name, pair in CHAR_MAP.items():
        if name.lower() in t:
            actor_id = pair[1] if modern and pair[1] else pair[0]
            if actor_id in RIG_FILES:
                found.append((name, actor_id))
    if "дед мороз" in t and "ded_moroz" in RIG_FILES:
        found.append(("Дед Мороз", "ded_moroz"))
    if "снегуроч" in t and "snegurochka" in RIG_FILES:
        found.append(("Снегурочка", "snegurochka"))
    unique = []
    seen = set()
    for name, actor_id in found:
        if actor_id not in seen:
            seen.add(actor_id)
            unique.append((name, actor_id))
    return unique[:3]

def acting_action_for(scene):
    t = (scene["chapter"] + " " + scene["title"] + " " + scene["description"]).lower()
    if any(x in t for x in ("одинок", "пустой дом", "потер", "воспомин", "исчез", "прощ")):
        return "sad"
    if any(x in t for x in ("велосипед", "идёт", "идут", "проходит", "шагает", "движется")):
        return "walk"
    if any(x in t for x in ("карта", "схема", "архив", "расслед", "сравнение", "показывает")):
        return "explain"
    if any(x in t for x in ("праздник", "подар", "встречает", "подходит", "здравствуйте")):
        return "greet"
    if any(x in t for x in ("аномал", "энерги", "светящ", "разлом", "появлен", "вспыш")):
        return "react"
    if any(x in t for x in ("разговор", "диалог", "спрашивает", "отвечает")):
        return "ponder"
    return "listen"

def acting_emotion_for(scene):
    t = (scene["chapter"] + " " + scene["title"] + " " + scene["description"]).lower()
    if any(x in t for x in ("одинок", "пустой дом", "потер", "воспомин", "исчез", "прощ", "печаль")):
        return "sad"
    if any(x in t for x in ("страх", "опас", "тревог", "неизвест")):
        return "fear"
    if any(x in t for x in ("праздник", "подар", "счаст", "вместе", "друзья", "семья")):
        return "joy"
    if any(x in t for x in ("аномал", "энерги", "светящ", "появлен", "разлом", "необыч")):
        return "surprise"
    return "curious"

def camera_move_for(scene):
    t = (scene["chapter"] + " " + scene["title"] + " " + scene["description"]).lower()
    if any(x in t for x in ("архив", "карта", "схема", "доказательств", "сравнение")):
        return "pan_right"
    if any(x in t for x in ("одинок", "пустой дом", "память", "воспомин", "финальный кадр")):
        return "push_in"
    if any(x in t for x in ("лес", "велосипед", "идёт", "проходит", "обходит")):
        return "track_left"
    if any(x in t for x in ("посох", "появлен", "предмет", "артефакт")):
        return "orbit_right"
    if any(x in t for x in ("праздник", "деревня", "панорам", "площад")):
        return "pull_out"
    return ("push_in", "pan_left", "pan_right", "track_left", "orbit_right")[scene["index"] % 5]

def profile_key(profile):
    return f"{profile['action']}__{profile['emotion']}"

def actor_layout(count):
    """Cinema-scale framing: characters must read clearly at 1080p."""
    count = int(count)
    if count < 1:
        return [], 0, 0
    if count == 1:
        return [0.50], 1040, 1030
    if count == 2:
        return [0.29, 0.71], 790, 970
    if count == 3:
        return [0.18, 0.50, 0.82], 590, 900
    centers = [0.10 + 0.80 * index / (count - 1) for index in range(count)]
    max_width = min(500, max(300, int(W * 0.80 / count)))
    return centers, max_width, 850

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
    fx_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fx_draw = ImageDraw.Draw(fx_layer, "RGBA")
    if any(x in text for x in ("энерги", "аномал", "посох", "разлом", "светящ")):
        # Replace the crude solid cyan disc with a restrained layered anomaly:
        # soft volumetric glow, fine orbit filaments and individually-sized sparks.
        cx, cy = int(W * (.48 + rng.uniform(-.06, .06))), int(H * (.43 + rng.uniform(-.05, .05)))
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow, "RGBA")
        gd.ellipse((cx-260, cy-230, cx+260, cy+230), fill=(73, 198, 218, 48))
        glow = glow.filter(ImageFilter.GaussianBlur(92))
        fx_layer = Image.alpha_composite(fx_layer, glow)
        fx_draw = ImageDraw.Draw(fx_layer, "RGBA")
        for radius, alpha, width in ((150, 95, 2), (194, 58, 1), (228, 34, 1)):
            box = (cx-radius, cy-radius*.78, cx+radius, cy+radius*.78)
            fx_draw.arc(box, start=12 + seed % 70, end=292 + seed % 50, fill=(150, 236, 245, alpha), width=width)
        for _ in range(72):
            angle = rng.random() * math.tau
            radius = rng.uniform(78, 260)
            x, y = cx + math.cos(angle)*radius, cy + math.sin(angle)*radius*.76
            r = rng.choice((1, 1, 2, 3))
            alpha = rng.randint(55, 175)
            fx_draw.ellipse((x-r, y-r, x+r, y+r), fill=(185, 245, 248, alpha))
        for _ in range(12):
            x, y = rng.uniform(cx-260, cx+260), rng.uniform(cy-190, cy+190)
            fx_draw.line((x-18, y+7, x, y, x+24, y-12), fill=(172, 238, 246, 85), width=1)
    if any(x in text for x in ("зим", "снег", "метел", "снегуроч", "дед мороз")):
        # Three depth planes; tiny distant flakes and a few soft foreground flakes.
        for plane, amount in ((0, 150), (1, 95), (2, 34)):
            for _ in range(amount):
                x, y = rng.randrange(W), rng.randrange(H)
                r = (1, 2) if plane == 0 else ((2, 3) if plane == 1 else (3, 5))
                size = rng.choice(r)
                alpha = rng.randint(35, 105) if plane == 0 else rng.randint(55, 145)
                fx_draw.ellipse((x-size, y-size, x+size, y+size), fill=(242, 249, 255, alpha))
    # Subtle edge falloff adds depth without crushing the original artwork.
    vignette = Image.new("L", (W, H), 0)
    vd = ImageDraw.Draw(vignette)
    for inset in range(0, 330, 18):
        alpha = int(2 + (inset / 330) ** 2 * 13)
        vd.rectangle((inset, inset*.55, W-inset, H-inset*.55), outline=alpha, width=18)
    shade = Image.new("RGBA", (W, H), (4, 9, 18, 0))
    shade.putalpha(vignette)
    fx_layer = Image.alpha_composite(fx_layer, shade)
    bg = Image.alpha_composite(bg, fx_layer)
    # Character layers are rendered later from Blender armature rigs as animated RGBA sequences.
    # Never paste source sheets here: some legacy holiday sheets contain a baked checkerboard.
    cast_layer = Image.new("RGBA", (W,H), (0,0,0,0))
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
    if words < 4000:
        raise RuntimeError(f"Narration is too short for the 30-minute screenplay after combining the main documentary and 13 narrator-room beats: {words} words (minimum 4000)")
    (ROOT / "production" / "narration-ru.txt").write_text(narration + "\n", encoding="utf-8")
    for scene in scenes:
        scene["location"] = location_for(scene)
        scene["characters"] = [actor_id for _, actor_id in character_paths(scene["description"])]
        scene["character_names"] = [name for name, _ in character_paths(scene["description"])]
        for line in scene.get("dialogue", []):
            if line["actor_id"] not in scene["characters"]:
                scene["characters"].append(line["actor_id"])
        scene["acting_action"] = acting_action_for(scene)
        scene["acting_emotion"] = acting_emotion_for(scene)
        scene["camera_move"] = camera_move_for(scene)
        scene["acting_profiles"] = [
            {"actor_id": actor_id, "action": scene["acting_action"], "emotion": scene["acting_emotion"]}
            for actor_id in scene["characters"]
        ]
        scene.update(compose(scene))
        scene["narration_words"] = len(scene["narration"].split())
    WORK.mkdir(parents=True, exist_ok=True)
    manifest = {
        "source": str(SCRIPT.relative_to(ROOT)),
        "narrator_room_script": str(ROOM_SCRIPT.relative_to(ROOT)),
        "scene_count": len(scenes),
        "narration_word_count": words,
        "presenter_room_cutins": sum(1 for s in scenes if s["presenter_room"]),
        "render_pipeline": "Blender 3D environments + armature-driven transparent animated character passes",
        "scenes": scenes,
    }
    (WORK / "scene-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "status": "prepared", "scenes": len(scenes), "narration_words": words,
        "presenter_room_cutins": manifest["presenter_room_cutins"],
        "locations": sorted({s["location"] for s in scenes})
    }, ensure_ascii=False))

def validate_actor_pass(actor_id, output_dir, expected_frames):
    frames = sorted(output_dir.glob("frame_*.png"))
    if len(frames) != expected_frames:
        raise RuntimeError(f"{actor_id}: expected {expected_frames} RGBA frames, found {len(frames)} in {output_dir}")
    with Image.open(frames[0]) as validation:
        validation.verify()
    with Image.open(frames[0]) as frame:
        if frame.mode != "RGBA":
            raise RuntimeError(f"{actor_id}: render is {frame.mode}, expected RGBA")
        alpha_min, alpha_max = frame.getchannel("A").getextrema()
        if alpha_min >= 255 or alpha_max <= 0:
            raise RuntimeError(f"{actor_id}: render has no usable transparent alpha")
    return frames, [alpha_min, alpha_max]

def render_actor_pass(actor_id, action, emotion, output_dir, frame_count=96, lipsync_file=None, render_fps=FPS):
    rig_rel = RIG_FILES.get(actor_id)
    if not rig_rel:
        raise RuntimeError(f"No Blender rig registered for screenplay actor: {actor_id}")
    rig_path = ROOT / rig_rel
    if not rig_path.is_file():
        raise RuntimeError(f"Missing Blender rig for {actor_id}: {rig_path}")
    output_dir.mkdir(parents=True, exist_ok=True)
    lipsync_digest = (
        hashlib.sha256(Path(lipsync_file).read_bytes()).hexdigest()
        if lipsync_file else None
    )
    request = {
        "renderer_version": RIG_RENDER_VERSION, "engine": RIG_RENDER_ENGINE,
        "actor": actor_id, "action": action, "emotion": emotion,
        "frames": frame_count, "fps": render_fps, "lipsync_sha256": lipsync_digest,
    }
    request_path = output_dir / "render-request.json"
    try:
        previous_request = json.loads(request_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous_request = None
    if previous_request != request:
        # Never mix images from different rigs, engine settings, actions or viseme tracks.
        for stale in output_dir.glob("frame_*.png"):
            stale.unlink()
        (output_dir / "acting-pass.json").unlink(missing_ok=True)
        request_path.write_text(json.dumps(request, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Compatible partial frame sets are retained; Blender skips valid frames and
    # continues at the first missing/corrupt image after an interrupted job.
    existing = sorted(output_dir.glob("frame_*.png"))
    if len(existing) == frame_count:
        try:
            frames, alpha = validate_actor_pass(actor_id, output_dir, frame_count)
            report_path = output_dir / "acting-pass.json"
            report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {}
            if (report.get("actor") == actor_id and report.get("action") == action
                    and report.get("emotion") == emotion and report.get("frames") == frame_count
                    and report.get("fps") == render_fps
                    and report.get("render_engine") == RIG_RENDER_ENGINE
                    and report.get("viseme_cues", 0) == (
                        len(json.loads(Path(lipsync_file).read_text(encoding="utf-8")).get("mouthCues", []))
                        if lipsync_file else 0
                    )):
                print(json.dumps({"actor": actor_id, "frames": frame_count, "cache": "hit"}))
                return frames
        except (OSError, ValueError, RuntimeError):
            pass
    run([
        "blender", "--background", str(rig_path),
        "--python", str(ACTOR_RENDER_SCRIPT), "--",
        actor_id, str(output_dir), action, emotion, str(frame_count),
        str(lipsync_file) if lipsync_file else "-", str(render_fps)
    ])
    frames, alpha = validate_actor_pass(actor_id, output_dir, frame_count)
    print(json.dumps({
        "actor": actor_id, "action": action, "emotion": emotion,
        "frames": len(frames), "alpha_extrema": alpha, "rig": rig_rel,
        "lipsync": bool(lipsync_file)
    }, ensure_ascii=False))
    return frames

def render_actor_rigs():
    """Render scene-directed performances in parallel at 12 fps; interpolate to 24 fps in FFmpeg."""
    manifest_path = WORK / "scene-manifest.json"
    timeline_path = ROOT / "build" / "audio" / "narration-timeline.json"
    if not manifest_path.is_file():
        raise RuntimeError("Scene manifest missing; run --prepare before --render-actors.")
    if not timeline_path.is_file():
        raise RuntimeError("Fish Audio timeline missing; generate speech and lip-sync cues before --render-actors.")
    if not ACTOR_RENDER_SCRIPT.is_file():
        raise RuntimeError(f"Missing animated rig renderer: {ACTOR_RENDER_SCRIPT}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
    timeline_by_index = {item["scene_index"]: item for item in timeline.get("scenes", [])}

    tasks = []
    scene_actor_passes = 0
    scene_actor_frames = 0
    dialogue_count = 0
    dialogue_frames = 0

    # Keep every scene and spoken line at its original duration. Only sample the
    # rig at 12 fps; the compositor frame-blends to the 24-fps master timeline.
    for scene in manifest["scenes"]:
        timeline_scene = timeline_by_index.get(scene["index"])
        if timeline_scene is None:
            raise RuntimeError(f"Missing audio timeline for scene {scene['index']}")
        narration_segment = timeline_scene.get("narration")
        if not narration_segment:
            continue
        timeline_frames = int(narration_segment["frame_count"])
        if timeline_frames < 2:
            raise RuntimeError(f"Scene {scene['index']} has too few narration frames for a character performance.")
        for profile in scene.get("acting_profiles", []):
            actor_id = profile["actor_id"]
            output_dir = RIGGED_CHARACTERS / actor_id / f"scene_{scene['index'] + 1:03d}_narration"
            sampled_frames = max(2, math.ceil(timeline_frames * RIG_RENDER_FPS / FPS))
            tasks.append({
                "kind": "scene", "target": profile, "actor_id": actor_id,
                "action": profile["action"], "emotion": profile["emotion"],
                "output_dir": output_dir, "sampled_frames": sampled_frames,
                "timeline_frames": timeline_frames, "lipsync_file": None,
            })
            scene_actor_passes += 1
            scene_actor_frames += timeline_frames

    for scene in manifest["scenes"]:
        timeline_scene = timeline_by_index[scene["index"]]
        dialogue = timeline_scene.get("dialogue", [])
        if len(dialogue) != len(scene.get("dialogue", [])):
            raise RuntimeError(
                f"Dialogue count mismatch in scene {scene['index']}: "
                f"screenplay={len(scene.get('dialogue', []))}, audio={len(dialogue)}"
            )
        for line in dialogue:
            actor_id = line["speaker_actor_id"]
            lipsync_file = ROOT / line.get("lip_sync_file", "")
            if not line.get("lip_sync_file") or not lipsync_file.is_file():
                raise RuntimeError(
                    f"Missing Rhubarb phoneme cues for scene {scene['index']} line {line.get('line_index')}"
                )
            output_dir = RIGGED_CHARACTERS / actor_id / (
                f"dialogue_scene_{scene['index'] + 1:03d}_line_{int(line['line_index']) + 1:02d}"
            )
            timeline_frames = int(line["frame_count"])
            sampled_frames = max(2, math.ceil(timeline_frames * RIG_RENDER_FPS / FPS))
            tasks.append({
                "kind": "dialogue", "target": line, "actor_id": actor_id,
                "action": line.get("speaker_action", "speak"),
                "emotion": line.get("speaker_emotion", "neutral"),
                "output_dir": output_dir, "sampled_frames": sampled_frames,
                "timeline_frames": timeline_frames, "lipsync_file": lipsync_file,
            })
            dialogue_count += 1
            dialogue_frames += timeline_frames

    if not tasks:
        raise RuntimeError("No character performance or dialogue passes were scheduled.")

    # Use a measured EEVEE render rate to select the highest practical sample rate.
    benchmark_path = ROOT / "build" / "rig-benchmark" / "render-benchmark.json"
    selected_render_fps = RIG_RENDER_FPS
    benchmark_seconds_per_frame = None
    estimated_seconds = None
    if benchmark_path.is_file():
        benchmark = json.loads(benchmark_path.read_text(encoding="utf-8"))
        if benchmark.get("render_engine") != RIG_RENDER_ENGINE:
            raise RuntimeError(
                f"Renderer benchmark used {benchmark.get('render_engine')}, expected {RIG_RENDER_ENGINE}"
            )
        benchmark_seconds_per_frame = float(benchmark["seconds_per_frame"])
        if not math.isfinite(benchmark_seconds_per_frame) or benchmark_seconds_per_frame <= 0:
            raise RuntimeError(f"Invalid renderer benchmark rate: {benchmark_seconds_per_frame}")
        while selected_render_fps > 4:
            planned_frames = sum(
                max(2, math.ceil(task["timeline_frames"] * selected_render_fps / FPS))
                for task in tasks
            )
            estimate = planned_frames * benchmark_seconds_per_frame * 1.35 / RIG_RENDER_WORKERS
            if estimate <= RIG_RENDER_BUDGET_SECONDS:
                break
            selected_render_fps = max(4, selected_render_fps - 2)
        planned_frames = sum(
            max(2, math.ceil(task["timeline_frames"] * selected_render_fps / FPS))
            for task in tasks
        )
        estimated_seconds = planned_frames * benchmark_seconds_per_frame * 1.35 / RIG_RENDER_WORKERS
        if estimated_seconds > RIG_RENDER_BUDGET_SECONDS:
            raise RuntimeError(
                "Character render plan exceeds the 5.25-hour safety budget even at 4 fps: "
                f"{estimated_seconds / 3600:.2f}h predicted from the measured EEVEE benchmark. "
                "Refusing to start a render that cannot reliably finish within the Actions job."
            )
    for task in tasks:
        task["sampled_frames"] = max(
            2, math.ceil(task["timeline_frames"] * selected_render_fps / FPS)
        )
        task["render_fps"] = selected_render_fps

    print(json.dumps({
        "status": "character_render_plan", "requested_fps": RIG_RENDER_FPS,
        "selected_fps": selected_render_fps, "workers": RIG_RENDER_WORKERS,
        "benchmark_seconds_per_frame": benchmark_seconds_per_frame,
        "estimated_render_hours": round(estimated_seconds / 3600, 2) if estimated_seconds is not None else None,
        "total_sampled_frames": sum(task["sampled_frames"] for task in tasks),
        "task_count": len(tasks),
    }, ensure_ascii=False), flush=True)

    # Two independent Blender processes run concurrently; every task has a unique output dir.
    with ThreadPoolExecutor(max_workers=RIG_RENDER_WORKERS) as pool:
        future_to_task = {
            pool.submit(
                render_actor_pass, task["actor_id"], task["action"], task["emotion"],
                task["output_dir"], task["sampled_frames"], task["lipsync_file"], task["render_fps"]
            ): task
            for task in tasks
        }
        completed = 0
        for future in as_completed(future_to_task):
            task = future_to_task[future]
            future.result()
            target = task["target"]
            target["frames_dir"] = str(task["output_dir"].relative_to(ROOT))
            target["render_fps"] = task["render_fps"]
            target["rendered_frame_count"] = task["sampled_frames"]
            if task["kind"] == "scene":
                target["frame_count"] = task["timeline_frames"]
            completed += 1
            print(json.dumps({
                "status": "character_pass_completed", "completed_passes": completed,
                "total_passes": len(tasks), "actor": task["actor_id"], "kind": task["kind"],
                "timeline_frames": task["timeline_frames"], "rendered_frames": task["sampled_frames"],
                "render_fps": task["render_fps"],
            }, ensure_ascii=False), flush=True)

    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    timeline_path.write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Use each unique scene pass first frame for the contact-sheet still.
    for scene in manifest["scenes"]:
        profiles = scene.get("acting_profiles", [])
        if not profiles:
            continue
        canvas = Image.open(ROOT / scene["still"]).convert("RGBA")
        for index, profile in enumerate(profiles):
            actor_id = profile["actor_id"]
            frame_path = ROOT / profile["frames_dir"] / "frame_0001.png"
            actor = Image.open(frame_path).convert("RGBA")
            bbox = actor.getchannel("A").point(lambda value: 255 if value > 12 else 0).getbbox()
            if not bbox:
                raise RuntimeError(f"{actor_id}: transparent acting frame contains no visible pixels")
            actor = actor.crop(bbox)
            count = len(profiles)
            centers, max_w, max_h = actor_layout(count)
            actor.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
            x = int(W * centers[index] - actor.width / 2)
            y = H - actor.height - 26
            canvas.alpha_composite(actor, (x, y))
        canvas.convert("RGB").save(ROOT / scene["still"], quality=95)

    print(json.dumps({
        "status": "parallel_rigged_passes_ready", "render_fps": selected_render_fps,
        "workers": RIG_RENDER_WORKERS, "scene_specific_actor_passes": scene_actor_passes,
        "scene_timeline_frames": scene_actor_frames, "character_dialogue_passes": dialogue_count,
        "dialogue_timeline_frames": dialogue_frames,
        "total_sampled_frames": sum(task["sampled_frames"] for task in tasks),
        "characters": sorted({task["actor_id"] for task in tasks}),
    }, ensure_ascii=False), flush=True)

def render_location_clip(background, actor_profiles, destination, duration, seed,
                         camera_move="push_in", closeup=False):
    """Composite an original 3D-set render with scene-specific RGBA performances."""
    total_frames = max(1, int(round(duration * 24)))
    progress = f"on/{total_frames}"
    zoom = {
        "pull_out": f"1.045-0.040*{progress}",
        "push_in": f"1.000+0.045*{progress}",
        "pan_left": f"1.018+0.012*{progress}",
        "pan_right": f"1.018+0.012*{progress}",
        "track_left": f"1.025+0.010*{progress}",
        "orbit_right": f"1.025+0.010*{progress}",
    }.get(camera_move, f"1.000+0.035*{progress}")
    center_x = "iw/2-iw/zoom/2"
    center_y = "ih/2-ih/zoom/2"
    x_expr = {
        "pan_left": f"(iw-iw/zoom)*(0.78-0.56*{progress})",
        "pan_right": f"(iw-iw/zoom)*(0.22+0.56*{progress})",
        "track_left": f"(iw-iw/zoom)*(0.12+0.70*{progress})",
        "orbit_right": f"(iw-iw/zoom)*(0.70-0.40*{progress})",
    }.get(camera_move, center_x)
    y_expr = {
        "orbit_right": f"(ih-ih/zoom)*(0.30+0.18*{progress})",
    }.get(camera_move, center_y)
    filters = [
        f"[0:v]scale=2000:1125:force_original_aspect_ratio=increase,crop=2000:1125,"
        f"zoompan=z='{zoom}':x='{x_expr}':y='{y_expr}':d=1:s=1920x1080:fps=24[bg]"
    ]

    profiles = []
    for profile in actor_profiles or []:
        if isinstance(profile, str):
            profile = {"actor_id": profile, "action": "listen", "emotion": "curious"}
        profiles.append(profile)

    if not profiles:
        filters.append("[bg]format=yuv420p[vout]")
    else:
        count = len(profiles)
        centers, max_w, max_h = actor_layout(count)
        if closeup and count == 1:
            max_w, max_h = 1320, 1060
        current = "bg"
        for index, profile in enumerate(profiles):
            actor_id = profile["actor_id"]
            input_index = index + 1
            phase = index * 1.37 + seed * 0.11
            if profile.get("frames_dir"):
                frame_dir = ROOT / profile["frames_dir"]
            else:
                frame_dir = RIGGED_CHARACTERS / actor_id / profile_key(profile)
            pattern = frame_dir / "frame_%04d.png"
            if not frame_dir.is_dir() or not (frame_dir / "frame_0001.png").is_file():
                raise RuntimeError(f"Missing scene-specific performance frames for {actor_id}: {pattern}")
            sample_fps = max(1, int(profile.get("render_fps", FPS)))
            # minterpolate ends at the final sampled timestamp ((N-1)/fps), not
            # at the full image-sequence duration (N/fps). Clone the last pose
            # for one source-frame interval so overlay=shortest cannot truncate
            # the dialogue/narration shot before its exact timeline frame count.
            hold_last_pose = 1.0 / sample_fps
            filters.append(
                f"[{input_index}:v]minterpolate=fps=24:mi_mode=mci:mc_mode=obmc:me_mode=bidir:vsbmc=1,"
                f"tpad=stop_mode=clone:stop_duration={hold_last_pose:.6f},format=rgba,scale={max_w}:{max_h}:"
                f"force_original_aspect_ratio=decrease:flags=lanczos[actor{index}]"
            )
            output_label = "vout" if index == count - 1 else f"comp{index}"
            filters.append(
                f"[{current}][actor{index}]overlay="
                f"x='W*{centers[index]}-w/2+sin(t*0.55+{phase:.3f})*3':"
                f"y='H-h-28+sin(t*1.15+{phase:.3f})*2':"
                f"shortest=1:format=auto:alpha=straight[{output_label}]"
            )
            current = output_label

    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-loop", "1", "-framerate", "24", "-i", str(background)
    ]
    for profile in profiles:
        actor_id = profile["actor_id"]
        frame_dir = ROOT / profile["frames_dir"] if profile.get("frames_dir") else (
            RIGGED_CHARACTERS / actor_id / profile_key(profile)
        )
        pattern = frame_dir / "frame_%04d.png"
        command.extend(["-framerate", str(int(profile.get("render_fps", FPS))), "-i", str(pattern)])
    command.extend([
        "-frames:v", str(total_frames), "-filter_complex", ";".join(filters),
        "-map", "[vout]", "-r", "24",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", str(destination)
    ])
    run(command)

def render_studio_clip(background, presenter_pattern, destination, duration, seed):
    """Animate the 3D narrator room with a finite, shot-specific camera move."""
    total_frames = max(1, int(round(duration * 24)))
    progress = f"on/{total_frames}"
    zoom = f"1.000+0.035*{progress}" if seed % 2 == 0 else f"1.030-0.025*{progress}"
    x_expr = (
        f"(iw-iw/zoom)*(0.18+0.54*{progress})"
        if seed % 3 == 0 else
        f"(iw-iw/zoom)*(0.72-0.54*{progress})"
        if seed % 3 == 1 else
        "iw/2-iw/zoom/2"
    )
    y_expr = f"(ih-ih/zoom)*(0.42+0.10*{progress})"
    vf = (
        f"[0:v]scale=2000:1125:force_original_aspect_ratio=increase,crop=2000:1125,"
        f"zoompan=z='{zoom}':x='{x_expr}':y='{y_expr}':d=1:s=1920x1080:fps=24[bg];"
        f"[1:v]format=rgba,scale=900:1350[host];"
        f"[bg][host]overlay=x=960:y=-55:shortest=1,format=yuv420p[v]"
    )
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-loop", "1", "-framerate", "24", "-i", str(background),
        "-framerate", "24", "-stream_loop", "-1", "-i", str(presenter_pattern),
        "-frames:v", str(total_frames), "-filter_complex", vf,
        "-map", "[v]", "-r", "24", "-an", "-c:v", "libx264",
        "-preset", "veryfast", "-crf", "20", str(destination)
    ])

def test_acting():
    """Render one actual character dialogue line with its Rhubarb-driven face and Fish Audio voice."""
    manifest = json.loads((WORK / "scene-manifest.json").read_text(encoding="utf-8"))
    timeline_path = ROOT / "build" / "audio" / "narration-timeline.json"
    if not timeline_path.is_file():
        raise RuntimeError("Fish Audio scene timeline is missing; run scripts/fish_tts.py first.")
    timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
    timeline_by_index = {item["scene_index"]: item for item in timeline["scenes"]}

    selected = None
    for scene in manifest["scenes"]:
        timeline_scene = timeline_by_index.get(scene["index"])
        if not timeline_scene:
            continue
        for line in timeline_scene.get("dialogue", []):
            if line.get("frames_dir") and line.get("lip_sync_file"):
                selected = (scene, line)
                break
        if selected:
            break
    if selected is None:
        raise RuntimeError("No rendered character dialogue pass with Rhubarb cues was found.")

    scene, line = selected
    background = ROOT / scene["background"]
    audio = ROOT / line["audio_file"]
    frame_dir = ROOT / line["frames_dir"]
    if not background.is_file() or not audio.is_file() or not (frame_dir / "frame_0001.png").is_file():
        raise RuntimeError("Dialogue acting test is missing its 3D background, WAV or RGBA frame sequence.")
    duration = float(line["duration_seconds"])
    silent = WORK / "dialogue-lipsync-test-silent.mp4"
    destination = ROOT / "build" / "acting-test" / "character-dialogue-lipsync-test.mp4"
    destination.parent.mkdir(parents=True, exist_ok=True)

    profile = {
        "actor_id": line["speaker_actor_id"],
        "action": line.get("speaker_action", "listen"),
        "emotion": line.get("speaker_emotion", "neutral"),
        "frames_dir": line["frames_dir"],
        "render_fps": line.get("render_fps", FPS),
    }
    render_location_clip(
        background, [profile], silent, duration, int(scene["index"]),
        camera_move=scene.get("camera_move", "push_in"), closeup=True
    )
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(silent), "-i", str(audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-frames:v", str(int(line["frame_count"])),
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", str(destination)
    ])
    metadata = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration,size:stream=codec_type,width,height,r_frame_rate,sample_rate,duration,nb_frames",
        "-of", "json", str(destination)
    ]))
    video = next((s for s in metadata.get("streams", []) if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in metadata.get("streams", []) if s.get("codec_type") == "audio"), None)
    output_duration = float(metadata["format"]["duration"])
    if not video or video.get("width") != W or video.get("height") != H or not audio_stream:
        raise RuntimeError(f"Character dialogue integration test has invalid media streams: {metadata}")
    video_duration = float(video.get("duration", output_duration))
    audio_duration = float(audio_stream.get("duration", output_duration))
    av_delta = abs(video_duration - audio_duration)
    duration_tolerance = 0.08
    if (
        abs(video_duration - duration) > duration_tolerance
        or abs(audio_duration - duration) > duration_tolerance
        or av_delta > duration_tolerance
        or destination.stat().st_size < 100_000
    ):
        raise RuntimeError(
            "Character dialogue test failed per-stream duration/size validation: "
            f"expected={duration:.3f}s video={video_duration:.3f}s "
            f"audio={audio_duration:.3f}s A/V delta={av_delta:.3f}s "
            f"metadata={metadata}"
        )

    lipsync = json.loads((ROOT / line["lip_sync_file"]).read_text(encoding="utf-8"))
    report = {
        "status": "character_dialogue_rhubarb_lipsync_test_passed",
        "scene": scene["title"],
        "speaker_actor_id": line["speaker_actor_id"],
        "speaker_role": line["speaker_role"],
        "emotion": line["speaker_emotion"],
        "action": line["speaker_action"],
        "viseme_cue_count": len(lipsync.get("mouthCues", [])),
        "duration_seconds": output_duration,
        "video": video,
        "audio": audio_stream,
        "file": str(destination.relative_to(ROOT)),
        "bytes": destination.stat().st_size
    }
    (destination.parent / "character-dialogue-lipsync-test-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False))

def assemble():
    audio = ROOT / "build" / "audio" / "narration-master.wav"
    timeline_path = ROOT / "build" / "audio" / "narration-timeline.json"
    manifest_path = WORK / "scene-manifest.json"
    if not audio.is_file() or not timeline_path.is_file() or not manifest_path.is_file():
        raise RuntimeError("Fish Audio master, scene timeline or scene manifest is missing.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    scenes = manifest["scenes"]
    timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
    timeline_scenes = timeline.get("scenes", [])
    if len(timeline_scenes) != len(scenes):
        raise RuntimeError(
            f"Fish timeline has {len(timeline_scenes)} scenes but screenplay has {len(scenes)}"
        )
    timeline_by_index = {item["scene_index"]: item for item in timeline_scenes}

    for scene in scenes:
        item = timeline_by_index.get(scene["index"])
        if item is None:
            raise RuntimeError(f"Missing Fish audio timing for scene {scene['index']}: {scene['title']}")
        if bool(item.get("presenter")) != bool(scene.get("presenter_room")):
            raise RuntimeError(f"Presenter audio/video mismatch in scene {scene['index']}")
        if len(item.get("dialogue", [])) != len(scene.get("dialogue", [])):
            raise RuntimeError(
                f"Character dialogue audio mismatch in scene {scene['index']}: "
                f"script={len(scene.get('dialogue', []))}, audio={len(item.get('dialogue', []))}"
            )
        if not item.get("narration") and not item.get("presenter") and not item.get("dialogue"):
            raise RuntimeError(f"Scene {scene['index']} has no Fish Audio speech segment")
        for line in item.get("dialogue", []):
            for key in ("audio_file", "lip_sync_file", "frames_dir", "speaker_actor_id"):
                if not line.get(key):
                    raise RuntimeError(
                        f"Dialogue segment missing {key}: scene={scene['index']} line={line.get('line_index')}"
                    )
            if not (ROOT / line["audio_file"]).is_file():
                raise RuntimeError(f"Missing Fish Audio dialogue WAV: {line['audio_file']}")
            if not (ROOT / line["lip_sync_file"]).is_file():
                raise RuntimeError(f"Missing Rhubarb viseme cues: {line['lip_sync_file']}")
            if not (ROOT / line["frames_dir"] / "frame_0001.png").is_file():
                raise RuntimeError(f"Missing rendered speaking frames: {line['frames_dir']}")

    presenter_frames = sorted((ROOT / "build" / "hooded-presenter" / "frames").glob("frame_*.png"))
    if len(presenter_frames) != 96:
        raise RuntimeError(f"Expected 96 rendered presenter frames, found {len(presenter_frames)}")
    presenter_pattern = ROOT / "build" / "hooded-presenter" / "frames" / "frame_%04d.png"
    studio_background = LOCATIONS / "narrator_room.png"
    if not studio_background.is_file():
        raise RuntimeError("The 3D narrator room was not rendered.")

    audio_probe = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "json", str(audio)
    ]))
    audio_duration = float(audio_probe["format"]["duration"])
    expected_frames = sum(int(segment["frame_count"]) for segment in timeline.get("segments", []))
    expected_duration = expected_frames / 24.0
    if abs(audio_duration - expected_duration) > 0.08:
        raise RuntimeError(
            f"Fish Audio duration {audio_duration:.3f}s differs from timeline {expected_duration:.3f}s"
        )

    CLIPS.mkdir(parents=True, exist_ok=True)
    concat_rows = []
    studio_count = 0
    dialogue_count = 0
    rendered_frames = 0

    def append_clip(path):
        concat_rows.append(f"file '{path.resolve()}'")

    for i, scene in enumerate(scenes):
        item = timeline_by_index[scene["index"]]
        room = ROOT / scene["background"]
        presenter_segment = item.get("presenter")
        narration_segment = item.get("narration")
        dialogue_segments = sorted(item.get("dialogue", []), key=lambda line: int(line["line_index"]))

        # The hooded presenter remains in his own 3D studio during thirteen scripted cut-ins.
        if presenter_segment:
            studio_frames = int(presenter_segment["frame_count"])
            studio_duration = float(presenter_segment["duration_seconds"])
            if studio_frames < 1 or abs(studio_duration - studio_frames / 24.0) > 0.001:
                raise RuntimeError(f"Invalid presenter duration for scene {scene['index']}")
            studio_path = CLIPS / f"{i:03d}-studio.mp4"
            render_studio_clip(studio_background, presenter_pattern, studio_path, studio_duration, i)
            append_clip(studio_path)
            studio_count += 1
            rendered_frames += studio_frames

        # Each cast line receives a separate close-up, its own speaking pose and its own voice.
        for line_index, line in enumerate(dialogue_segments):
            line_frames = int(line["frame_count"])
            line_duration = float(line["duration_seconds"])
            if line_frames < 1 or abs(line_duration - line_frames / 24.0) > 0.001:
                raise RuntimeError(
                    f"Invalid character dialogue duration in scene {scene['index']} line {line_index}"
                )
            profile = {
                "actor_id": line["speaker_actor_id"],
                "action": line.get("speaker_action", "listen"),
                "emotion": line.get("speaker_emotion", "neutral"),
                "frames_dir": line["frames_dir"],
                "render_fps": line.get("render_fps", FPS)
            }
            clip_path = CLIPS / f"{i:03d}-dialogue-{line_index:02d}.mp4"
            render_location_clip(
                room, [profile], clip_path, line_duration, i * 31 + line_index,
                camera_move="push_in", closeup=True
            )
            append_clip(clip_path)
            dialogue_count += 1
            rendered_frames += line_frames

        # The narration section is an ensemble/environment shot with scene-specific acting
        # and the chosen camera move, rather than one generic idle loop for every scene.
        if narration_segment:
            scene_frames = int(narration_segment["frame_count"])
            scene_duration = float(narration_segment["duration_seconds"])
            if scene_frames < 1 or abs(scene_duration - scene_frames / 24.0) > 0.001:
                raise RuntimeError(f"Invalid narration duration for scene {scene['index']}")
            destination = CLIPS / f"{i:03d}.mp4"
            render_location_clip(
                room, scene.get("acting_profiles", []), destination,
                scene_duration, i, camera_move=scene.get("camera_move", "push_in"),
                closeup=scene.get("acting_emotion") in ("sad", "fear") and len(scene.get("acting_profiles", [])) == 1
            )
            append_clip(destination)
            rendered_frames += scene_frames

    if rendered_frames != expected_frames:
        raise RuntimeError(
            f"Rendered video frame plan {rendered_frames} differs from Fish Audio frame plan {expected_frames}"
        )
    concat_file = WORK / "concat.txt"
    concat_file.write_text("\n".join(concat_rows) + "\n", encoding="utf-8")
    silent = WORK / "visual-master.mp4"
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-c", "copy", "-an", str(silent)
    ])

    OUT.mkdir(parents=True, exist_ok=True)
    final = OUT / "prostokvashino-story-film.mp4"
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(silent), "-i", str(audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-frames:v", str(expected_frames),
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", str(final)
    ])
    meta = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration,size:stream=codec_name,codec_type,width,height,r_frame_rate,sample_rate,channels,duration,nb_frames",
        "-of", "json", str(final)
    ]))
    streams = meta.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not video or video.get("width") != W or video.get("height") != H or not audio_stream:
        raise RuntimeError(f"Final film is missing a 1920x1080 video or AAC audio stream: {meta}")
    video_duration = float(video.get("duration", meta["format"]["duration"]))
    final_audio_duration = float(audio_stream.get("duration", meta["format"]["duration"]))
    av_delta = abs(video_duration - final_audio_duration)
    if abs(float(meta["format"]["duration"]) - expected_duration) > 0.12 or av_delta > 0.12:
        raise RuntimeError(
            f"Final audio/video sync outside tolerance: format={meta['format']['duration']} "
            f"video={video_duration:.3f}s audio={final_audio_duration:.3f}s "
            f"expected={expected_duration:.3f}s"
        )
    sync_report = {
        "status": "passed",
        "sync_method": "Fish Audio voice-specific presenter/dialogue/narration WAVs determine exact video frame counts; Rhubarb cues drive the speaking character mouth atlas",
        "fps": 24,
        "expected_video_frames": expected_frames,
        "rendered_video_frames": rendered_frames,
        "expected_duration_seconds": expected_duration,
        "master_audio_duration_seconds": audio_duration,
        "final_video_duration_seconds": video_duration,
        "final_audio_duration_seconds": final_audio_duration,
        "audio_video_delta_seconds": av_delta,
        "scene_count": len(scenes),
        "presenter_room_cutins": studio_count,
        "character_dialogue_segments": dialogue_count,
    }
    (OUT / "audio-video-sync-report.json").write_text(
        json.dumps(sync_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (OUT / "film-metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({**sync_report, "streams": streams}, ensure_ascii=False))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--assemble", action="store_true")
    parser.add_argument("--render-actors", action="store_true")
    parser.add_argument("--test-acting", action="store_true")
    args = parser.parse_args()
    if args.prepare:
        prepare()
    if args.render_actors:
        render_actor_rigs()
    if args.test_acting:
        test_acting()
    if args.assemble:
        assemble()
    if not args.prepare and not args.assemble and not args.render_actors and not args.test_acting:
        parser.error("Choose --prepare, --render-actors, --test-acting or --assemble")
