#!/usr/bin/env python3
"""Fast, offline preflight for screenplay parsing and narrator-room cut-ins."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "build_story_film.py"

spec = importlib.util.spec_from_file_location("build_story_film", MODULE_PATH)
if spec is None or spec.loader is None:
    raise RuntimeError(f"Cannot load screenplay builder: {MODULE_PATH}")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

beats = module.parse_room_beats()
scenes = module.get_scenes()
expected_chapters = 13
if len(beats) != expected_chapters:
    raise SystemExit(f"Expected {expected_chapters} narrator-room speeches, found {len(beats)}")
if len(scenes) != 35:
    raise SystemExit(f"Expected 35 screenplay scenes, found {len(scenes)}")

cutins = [scene for scene in scenes if scene["presenter_room"]]
if len(cutins) != expected_chapters:
    raise SystemExit(f"Expected {expected_chapters} studio cut-ins, found {len(cutins)}")

cutin_chapters = [scene["chapter"] for scene in cutins]
if len(set(cutin_chapters)) != expected_chapters:
    raise SystemExit("A narrator-room speech is duplicated or attached to the wrong chapter")

room_words = sum(len(text.split()) for text in beats.values())
main_words = sum(
    max(0, len(scene["narration"].split()) - len(scene["presenter_room_line"].split()))
    for scene in scenes
)
total_words = sum(len(scene["narration"].split()) for scene in scenes)
if room_words < 1250:
    raise SystemExit(f"Narrator-room script unexpectedly short: {room_words} words")
if main_words < 2700:
    raise SystemExit(f"Main documentary narration is below the 30-minute target: {main_words} words (minimum 2700)")
if total_words < 4000:
    raise SystemExit(f"Combined narration is below the 30-minute target: {total_words} words (minimum 4000)")
if any(not scene.get("main_narration") and not scene.get("presenter_room_line") for scene in scenes):
    raise SystemExit("A screenplay scene has no separately addressable Fish Audio narration segment")

required_locations = {
    "narrator_room", "village_summer", "village_winter", "house_interior",
    "post_office", "anomaly_forest", "artifact_chamber", "multiverse_hall",
    "evidence_archive",
}
resolved_locations = {module.location_for(scene) for scene in scenes}
unknown = resolved_locations - required_locations
if unknown:
    raise SystemExit(f"Scene references unbuilt 3D locations: {sorted(unknown)}")
if "narrator_room" not in required_locations:
    raise SystemExit("Narrator room is not in the 3D location set")

dialogue_lines = [(scene["index"], line) for scene in scenes for line in scene.get("dialogue", [])]
dialogue_roles = {
    role["role"]: role["reference_id"]
    for role in json.loads((ROOT / "production" / "voice-cast.json").read_text(encoding="utf-8")).get("roles", [])
}
dialogue_actor_ids = {line["actor_id"] for _, line in dialogue_lines}
actors = sorted(
    {actor_id for scene in scenes for _, actor_id in module.character_paths(scene["description"])}
    | dialogue_actor_ids
)
if len(dialogue_lines) < 30:
    raise SystemExit(f"Expected at least 30 original character dialogue lines, found {len(dialogue_lines)}")
for scene_index, line in dialogue_lines:
    if line.get("voice_role") not in dialogue_roles:
        raise SystemExit(
            f"Dialogue voice role is missing from voice-cast.json: scene={scene_index}, role={line.get('voice_role')}"
        )
    if not line.get("text", "").strip() or not line.get("emotion") or not line.get("action"):
        raise SystemExit(f"Incomplete character dialogue metadata in scene {scene_index}: {line}")
if not actors:
    raise SystemExit("Screenplay did not resolve any character rigs")

for cast_size in range(1, 9):
    centers, max_width, max_height = module.actor_layout(cast_size)
    if len(centers) != cast_size or any(not 0.0 < x < 1.0 for x in centers):
        raise SystemExit(f"Actor layout produced invalid centers for cast size {cast_size}: {centers}")
    if centers != sorted(centers) or max_width < 1 or max_height < 1:
        raise SystemExit(f"Actor layout is not ordered or has invalid bounds for cast size {cast_size}")
if len(module.actor_layout(4)[0]) != 4:
    raise SystemExit("Four-character ensemble placement is not supported")
missing_rigs = [actor_id for actor_id in actors if actor_id not in module.RIG_FILES or not (ROOT / module.RIG_FILES[actor_id]).is_file()]
if missing_rigs:
    raise SystemExit(f"Missing Blender character rigs: {missing_rigs}")
if not module.ACTOR_RENDER_SCRIPT.is_file():
    raise SystemExit(f"Missing animated rig renderer: {module.ACTOR_RENDER_SCRIPT}")

print(json.dumps({
    "status": "preflight_passed",
    "screenplay_scenes": len(scenes),
    "narrator_room_speeches": len(beats),
    "studio_cutins": len(cutins),
    "narrator_room_words": room_words,
    "main_narration_words": main_words,
    "combined_narration_words": total_words,
    "scene_locations": sorted(resolved_locations),
    "rigged_characters": actors,
    "original_character_dialogue_lines": len(dialogue_lines),
    "character_voice_roles": sorted({line["voice_role"] for _, line in dialogue_lines}),
}, ensure_ascii=False))
