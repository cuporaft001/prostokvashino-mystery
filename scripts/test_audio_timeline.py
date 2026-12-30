#!/usr/bin/env python3
"""Validate Fish Audio scene segments against their frame-accurate synchronization timeline."""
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
frame_total = 0
for scene in scenes:
    local_frames = 0
    for key in ("presenter", "narration"):
        segment = scene.get(key)
        if not segment:
            continue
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

print(json.dumps({
    "status": "fish_audio_timeline_validated",
    "scenes": len(scenes),
    "segments": segment_count,
    "frames": frame_total,
    "fps": fps,
    "duration_seconds": expected,
    "master_audio": str(master.relative_to(ROOT))
}, ensure_ascii=False))
