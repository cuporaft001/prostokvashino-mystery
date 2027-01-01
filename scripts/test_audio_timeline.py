#!/usr/bin/env python3
"""Validate every Fish Audio presenter, character and narrator segment and its lip-sync map."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIO = ROOT / "build" / "audio"
TIMELINE = AUDIO / "narration-timeline.json"


def duration(path: Path) -> float:
    payload = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "json", str(path)
    ])
    return float(json.loads(payload)["format"]["duration"])


timeline = json.loads(TIMELINE.read_text(encoding="utf-8"))
fps = int(timeline["fps"])
if fps != 24:
    raise SystemExit(f"Expected 24 fps timeline, got {fps}")
scenes = timeline.get("scenes", [])
if len(scenes) != int(timeline["scene_count"]) or not scenes:
    raise SystemExit("Fish Audio scene count does not match timeline metadata")

segment_count = 0
dialogue_count = 0
viseme_count = 0
frame_total = 0

for scene in scenes:
    local_frames = 0
    segments = []
    if scene.get("presenter"):
        segments.append(scene["presenter"])
    dialogue = scene.get("dialogue", [])
    for line in dialogue:
        segments.append(line)
        dialogue_count += 1
        lipsync_ref = line.get("lip_sync_file")
        if not lipsync_ref:
            raise SystemExit(
                f"Character dialogue has no Rhubarb cue reference: "
                f"scene={scene['scene_index']} line={line.get('line_index')}"
            )
        cue_path = ROOT / lipsync_ref
        if not cue_path.is_file() or cue_path.stat().st_size < 50:
            raise SystemExit(f"Character Rhubarb cue file missing or empty: {cue_path}")
        cue_data = json.loads(cue_path.read_text(encoding="utf-8"))
        cues = cue_data.get("mouthCues", [])
        if not cues:
            raise SystemExit(f"Character Rhubarb cue file contains no mouth cues: {cue_path}")
        if abs(float(cue_data.get("metadata", {}).get("duration", 0.0)) -
               float(line["duration_seconds"])) > 0.12:
            raise SystemExit(
                f"{cue_path}: Rhubarb duration differs from aligned dialogue duration "
                f"({cue_data.get('metadata', {}).get('duration')} vs {line['duration_seconds']})"
            )
        viseme_count += len(cues)
    if scene.get("narration"):
        segments.append(scene["narration"])

    for segment in segments:
        path = ROOT / segment["audio_file"]
        if not path.is_file() or path.stat().st_size < 4096:
            raise SystemExit(f"Fish Audio segment missing or empty: {path}")
        frames = int(segment["frame_count"])
        target = frames / fps
        actual = duration(path)
        if abs(actual - target) > 0.02:
            raise SystemExit(
                f"{path}: audio is {actual:.4f}s but timeline expects {target:.4f}s"
            )
        if not 0.90 <= float(segment["atempo_factor"]) <= 1.10:
            raise SystemExit(f"{path}: speech time correction exceeds the 10% safety limit")
        local_frames += frames
        segment_count += 1
    if local_frames != int(scene["frame_count"]):
        raise SystemExit(f"Scene {scene['scene_index']} frame subtotal does not match its segments")
    frame_total += local_frames

if dialogue_count != int(timeline.get("dialogue_segment_count", dialogue_count)):
    raise SystemExit("Character dialogue segment count does not match timeline metadata")
if frame_total != int(timeline["total_frames"]):
    raise SystemExit("Global frame count does not match the sum of Fish Audio segments")

master = ROOT / timeline["master_audio_file"]
if not master.is_file():
    raise SystemExit(f"Missing narration master WAV: {master}")
expected = frame_total / fps
actual_master = duration(master)
if abs(actual_master - expected) > 0.08:
    raise SystemExit(
        f"Master narration duration {actual_master:.3f}s != timeline {expected:.3f}s"
    )

# The finished screenplay targets approximately 30 minutes; reject a materially
# undersized or oversized audio master before expensive character rendering.
minimum_film_seconds = 28.5 * 60
maximum_film_seconds = 31.5 * 60
if not minimum_film_seconds <= expected <= maximum_film_seconds:
    raise SystemExit(
        f"Full screenplay audio duration {expected / 60:.2f} min is outside "
        f"the 28.5-31.5 minute delivery window."
    )

print(json.dumps({
    "status": "fish_audio_and_character_lipsync_timeline_validated",
    "scenes": len(scenes),
    "segments": segment_count,
    "character_dialogue_segments": dialogue_count,
    "rhubarb_viseme_cues": viseme_count,
    "frames": frame_total,
    "fps": fps,
    "duration_seconds": expected,
    "master_audio": str(master.relative_to(ROOT))
}, ensure_ascii=False))
