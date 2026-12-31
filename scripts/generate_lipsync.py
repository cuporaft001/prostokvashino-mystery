#!/usr/bin/env python3
"""Generate Rhubarb phoneme/viseme cue JSON for every Fish Audio character line."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TIMELINE = ROOT / "build" / "audio" / "narration-timeline.json"
OUT = ROOT / "build" / "audio" / "lipsync"


def write_timeline(payload):
    temp = TIMELINE.with_suffix(".json.tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, TIMELINE)


def resolve_rhubarb():
    configured = os.environ.get("RHUBARB_BIN", "").strip()
    candidate = Path(configured) if configured else None
    if candidate and candidate.is_file() and os.access(candidate, os.X_OK):
        return candidate
    located = shutil.which("rhubarb")
    if located:
        return Path(located)
    raise SystemExit("Rhubarb Lip Sync executable not found (set RHUBARB_BIN or add rhubarb to PATH).")


def main():
    if not TIMELINE.is_file():
        raise SystemExit(f"Fish Audio timeline is missing: {TIMELINE}")
    payload = json.loads(TIMELINE.read_text(encoding="utf-8"))
    scenes = payload.get("scenes", [])
    if not scenes:
        raise SystemExit("Fish Audio timeline contains no scenes.")

    rhubarb = resolve_rhubarb()
    OUT.mkdir(parents=True, exist_ok=True)
    generated = 0
    reused = 0
    total_cues = 0

    for scene in scenes:
        for line in scene.get("dialogue", []):
            audio = ROOT / line["audio_file"]
            if not audio.is_file() or audio.stat().st_size < 4096:
                raise RuntimeError(f"Character dialogue audio is missing or too small: {audio}")
            index = int(line["line_index"])
            destination = OUT / f"scene-{int(scene['scene_index']) + 1:03d}-line-{index + 1:02d}.json"

            valid_existing = False
            if destination.is_file():
                try:
                    existing = json.loads(destination.read_text(encoding="utf-8"))
                    valid_existing = bool(existing.get("mouthCues")) and bool(existing.get("metadata", {}).get("duration"))
                except (OSError, json.JSONDecodeError):
                    valid_existing = False

            if not valid_existing:
                subprocess.run([
                    str(rhubarb), "--recognizer", "phonetic", "-f", "json", "-o", str(destination), str(audio)
                ], check=True, cwd=str(rhubarb.parent))
                generated += 1
            else:
                reused += 1

            cues = json.loads(destination.read_text(encoding="utf-8"))
            if not cues.get("mouthCues"):
                raise RuntimeError(f"Rhubarb produced no phoneme cues for {destination}")
            if float(cues.get("metadata", {}).get("duration", 0.0)) <= 0:
                raise RuntimeError(f"Rhubarb metadata duration is invalid for {destination}")

            line["lip_sync_file"] = str(destination.relative_to(ROOT))
            line["rhubarb_cue_count"] = len(cues["mouthCues"])
            line["rhubarb_duration_seconds"] = float(cues["metadata"]["duration"])
            total_cues += len(cues["mouthCues"])
            print(json.dumps({
                "scene": scene["scene_index"],
                "line": index,
                "speaker": line.get("speaker_actor_id"),
                "viseme_cues": len(cues["mouthCues"]),
                "duration": cues["metadata"]["duration"],
                "status": "cached" if valid_existing else "generated"
            }, ensure_ascii=False))
            # Persist cue references incrementally; a later line failure does not
            # discard the lip-sync work already completed in this job.
            write_timeline(payload)

    dialogue_lines = sum(len(scene.get("dialogue", [])) for scene in scenes)
    if dialogue_lines == 0:
        raise SystemExit("No character dialogue lines were found in the Fish Audio timeline.")
    if generated + reused != dialogue_lines:
        raise RuntimeError("Not every character line received a Rhubarb cue file.")

    report = {
        "status": "passed",
        "rhubarb": str(rhubarb),
        "recognizer": "phonetic (language-independent; chosen for Russian speech)",
        "dialogue_lines": dialogue_lines,
        "generated_files": generated,
        "reused_files": reused,
        "total_viseme_cues": total_cues,
        "viseme_mapping": "Rhubarb A-H/X to the nearest available mouth-atlas shapes; categorical viseme approximation, not full phonetic facial capture"
    }
    report_path = OUT / "lipsync-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
