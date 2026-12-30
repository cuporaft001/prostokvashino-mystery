#!/usr/bin/env python3
"""Generate the Russian documentary narration with the project's Fish Audio REST API key."""
from __future__ import annotations
import json
import os
import re
import sys
import subprocess
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "production" / "narration-ru.txt"
OUT = ROOT / "build" / "audio"
OUT.mkdir(parents=True, exist_ok=True)
API_KEY = os.environ.get("FISH_API_KEY", "").strip()
if not API_KEY:
    raise SystemExit("FISH_API_KEY is missing from GitHub Actions secrets.")
MODEL = os.environ.get("FISH_MODEL", "s3-pro-free").strip()
DEFAULT_VOICE_ID = "2270bb203a424d1881678ba5e4b82b54"
VOICE = os.environ.get("FISH_REFERENCE_ID", "").strip() or DEFAULT_VOICE_ID

# The screenplay uses standalone Russian direction lines. Keep them as Fish Audio
# performance cues instead of deleting them as the previous script did.
DIRECTION_MAP = {
    "НИЗКИЙ ГОЛОС, МЕДЛЕННО, С НАПРЯЖЕНИЕМ": "[low voice, slow, tense]",
    "ПАУЗА": "[pause 1s]",
    "СПОКОЙНО, НАБЛЮДАТЕЛЬНО": "[calm, observant]",
    "С ТЁПЛОЙ ИНТОНАЦИЕЙ, ПОСТЕПЕННО СТАНОВЯСЬ СЕРЬЁЗНЕЕ": "[warm tone, gradually more serious]",
    "НАРАСТАЮЩЕЕ УДИВЛЕНИЕ": "[growing surprise]",
    "ТОРЖЕСТВЕННО, С ВНУТРЕННЕЙ СИЛОЙ": "[solemn, with quiet strength]",
    "СУХО, КАК В РАССЛЕДОВАНИИ, С ЛЁГКОЙ ИНТРИГОЙ": "[dry investigative delivery, with a hint of intrigue]",
    "МЕДЛЕННО, С ТРЕВОГОЙ": "[slowly, with unease]",
    "ДЛИННАЯ ПАУЗА": "[long pause 2s]",
    "СОЧУВСТВЕННО, НО С УВЕРЕННОСТЬЮ": "[sympathetic, assured]",
    "МЯГКО, С ЛЁГКОЙ ПЕЧАЛЬЮ": "[softly, with slight sadness]",
    "ИНТРИГУЮЩЕ, ПОСТЕПЕННО УСКОРЯЯСЬ": "[intriguing, gradually faster]",
    "ЧЁТКО, КАК В НАУЧНО-ПОПУЛЯРНОМ ФИЛЬМЕ": "[clear explanatory documentary style]",
    "НАПРЯЖЁННО, С ПАУЗАМИ": "[tense, with deliberate pauses]",
    "ТЁПЛО, НО С ГРУСТЬЮ": "[warm, but sad]",
    "МЕДЛЕННО, С НАПРЯЖЕНИЕМ, К ФИНАЛУ": "[slow, tense, building toward the ending]",
    "СНАЧАЛА ТИХО, ЗАТЕМ ЭМОЦИОНАЛЬНО И ВДОХНОВЛЯЮЩЕ": "[start quiet, then emotional and uplifting]",
    "ПОСЛЕДНИЕ ФРАЗЫ — НИЗКО, С ПАУЗАМИ": "[final lines low, with pauses]",
}
def normalize_narration(raw: str) -> str:
    lines = raw.splitlines()
    if lines and (lines[0].lstrip().startswith("#") or lines[0].strip().upper() in {
        "ТАЙНА ПРОСТОКВАШИНО: ЦЕНА ЧУДА", "ТАЙНА ПРОСТОКВАШИНО"
    }):
        lines = lines[1:]
    if lines and lines[0].strip().lower().startswith(("документальное расследование", "полнометражная версия")):
        lines = lines[1:]
    clean = []
    pending = []
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            cue = line[1:-1].strip()
            pending.append(DIRECTION_MAP.get(cue.upper(), f"[{cue}]"))
            continue
        if pending:
            line = " ".join(pending) + " " + line
            pending.clear()
        clean.append(line)
    if pending and clean:
        clean[-1] += " " + " ".join(pending)
    return re.sub(r"\s+", " ", " ".join(clean)).strip()

def split_chunks(text: str, limit: int = 2200) -> list[str]:
    """Keep complete sentences together while respecting the Fish Audio request limit."""
    sentences = re.split(r"(?<=[.!?…])\s+(?=(?!\[[^]]+\]))", text)
    chunks = []
    current = ""
    for sentence in sentences:
        if len(current) + len(sentence) + 1 > limit and current:
            chunks.append(current.strip())
            current = ""
        current += (" " if current else "") + sentence
    if current.strip():
        chunks.append(current.strip())
    # A single oversized sentence is split only as a last resort.
    bounded = []
    for chunk in chunks:
        while len(chunk) > limit:
            cut = chunk.rfind(" ", 0, limit)
            if cut < 1:
                cut = limit
            bounded.append(chunk[:cut].strip())
            chunk = chunk[cut:].strip()
        if chunk:
            bounded.append(chunk)
    return bounded


def request_audio(chunk: str, index: int, dest_dir: Path) -> Path:
    """Request a single scene chunk from Fish Audio, with bounded retries."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"part-{index:03d}.mp3"
    payload = {
        "text": chunk,
        "format": "mp3",
        "mp3_bitrate": 192,
        "reference_id": VOICE
    }
    request = Request(
        "https://api.fish.audio/v1/tts",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
            "model": MODEL,
            "User-Agent": "prostokvashino-mystery/1.4",
        },
        method="POST",
    )
    for attempt in range(4):
        try:
            with urlopen(request, timeout=180) as response:
                audio = response.read()
            if len(audio) < 1000:
                raise RuntimeError(f"Fish Audio returned unexpectedly small audio ({len(audio)} bytes)")
            dest.write_bytes(audio)
            return dest
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:1200]
            if exc.code == 429 and attempt < 3:
                time.sleep(2 ** (attempt + 1))
                continue
            raise RuntimeError(f"Fish Audio HTTP {exc.code}: {detail}") from exc
        except URLError:
            if attempt < 3:
                time.sleep(2 ** (attempt + 1))
                continue
            raise
    raise RuntimeError(f"Fish Audio retries exhausted for {dest.name}")


FPS = 24
SAMPLE_RATE = 48000
MANIFEST = ROOT / "build" / "story-film" / "scene-manifest.json"


def run(args):
    subprocess.run(args, check=True)


def probe_duration(path: Path) -> float:
    result = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "json", str(path)
    ])
    return float(json.loads(result)["format"]["duration"])


def concat_wav(parts: list[Path], destination: Path, list_file: Path):
    if not parts:
        raise RuntimeError(f"No Fish Audio parts to concatenate for {destination.name}")
    list_file.write_text(
        "".join(f"file '{path.resolve().as_posix()}'\n" for path in parts),
        encoding="utf-8"
    )
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "concat", "-safe", "0", "-i", str(list_file),
        "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE),
        "-c:a", "pcm_s16le", str(destination)
    ])


def synthesize_segment(text: str, scene_index: int, kind: str) -> dict | None:
    normalized = normalize_narration(text or "")
    if not normalized:
        return None
    label = f"scene-{scene_index + 1:03d}-{kind}"
    folder = OUT / "scene-audio" / label
    chunks = split_chunks(normalized)
    if not chunks:
        return None
    parts = [request_audio(chunk, i + 1, folder) for i, chunk in enumerate(chunks)]
    source_wav = folder / "source.wav"
    concat_wav(parts, source_wav, folder / "chunks.ffconcat")
    source_duration = probe_duration(source_wav)
    if source_duration <= 0.05:
        raise RuntimeError(f"Fish Audio returned a too-short segment for {label}: {source_duration:.3f}s")

    frame_count = max(1, int(round(source_duration * FPS)))
    target_duration = frame_count / FPS
    tempo = source_duration / target_duration
    if not 0.90 <= tempo <= 1.10:
        raise RuntimeError(f"{label}: frame-fit tempo {tempo:.4f} would alter speech too much")
    aligned_wav = folder / "aligned.wav"
    filter_chain = (
        f"atempo={tempo:.8f},"
        f"apad=whole_dur={target_duration:.8f},"
        f"atrim=duration={target_duration:.8f},"
        "asetpts=N/SR/TB"
    )
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(source_wav), "-af", filter_chain,
        "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le",
        str(aligned_wav)
    ])
    aligned_duration = probe_duration(aligned_wav)
    if abs(aligned_duration - target_duration) > 0.02:
        raise RuntimeError(
            f"{label}: aligned WAV length {aligned_duration:.4f}s != target {target_duration:.4f}s"
        )
    return {
        "scene_index": scene_index,
        "kind": kind,
        "text_characters": len(normalized),
        "word_count": len(normalized.split()),
        "chunk_count": len(parts),
        "source_duration_seconds": source_duration,
        "duration_seconds": target_duration,
        "frame_count": frame_count,
        "fps": FPS,
        "atempo_factor": tempo,
        "audio_file": str(aligned_wav.relative_to(ROOT)),
        "source_file": str(source_wav.relative_to(ROOT)),
        "provider": "Fish Audio API",
        "model": MODEL,
        "reference_id": VOICE
    }


def main():
    if not API_KEY:
        raise SystemExit("FISH_API_KEY is missing from GitHub Actions secrets.")
    if not MANIFEST.is_file():
        raise SystemExit(
            "Scene manifest is missing. Run scripts/build_story_film.py --prepare before Fish Audio."
        )
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    scenes = manifest.get("scenes", [])
    if not scenes:
        raise SystemExit("Scene manifest contains no narration segments.")

    timeline_scenes = []
    aligned_segments = []
    for scene in scenes:
        index = int(scene["index"])
        presenter_text = scene.get("presenter_room_line", "")
        main_text = scene.get("main_narration", "")
        presenter_segment = synthesize_segment(presenter_text, index, "presenter")
        narration_segment = synthesize_segment(main_text, index, "narration")
        if presenter_segment:
            aligned_segments.append(ROOT / presenter_segment["audio_file"])
        if narration_segment:
            aligned_segments.append(ROOT / narration_segment["audio_file"])
        segment_frames = sum(
            int(x["frame_count"]) for x in (presenter_segment, narration_segment) if x
        )
        if segment_frames <= 0:
            raise RuntimeError(f"Scene {index} has no generated Fish Audio speech.")
        timeline_scenes.append({
            "scene_index": index,
            "chapter": scene.get("chapter"),
            "title": scene.get("title"),
            "presenter": presenter_segment,
            "narration": narration_segment,
            "frame_count": segment_frames,
            "duration_seconds": segment_frames / FPS
        })
        print(json.dumps({
            "scene": index,
            "title": scene.get("title"),
            "presenter_seconds": presenter_segment["duration_seconds"] if presenter_segment else 0,
            "narration_seconds": narration_segment["duration_seconds"] if narration_segment else 0,
            "frames": segment_frames
        }, ensure_ascii=False))

    audio_dir = OUT / "aligned"
    audio_dir.mkdir(parents=True, exist_ok=True)
    master_wav = OUT / "narration-master.wav"
    concat_wav(
        aligned_segments,
        master_wav,
        audio_dir / "scene-segments.ffconcat"
    )
    total_frames = sum(int(item["frame_count"]) for item in timeline_scenes)
    expected_duration = total_frames / FPS
    master_duration = probe_duration(master_wav)
    if abs(master_duration - expected_duration) > 0.08:
        raise RuntimeError(
            f"Master Fish Audio WAV duration {master_duration:.3f}s differs from frame timeline "
            f"{expected_duration:.3f}s"
        )

    mp3 = OUT / "narration-ru.mp3"
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(master_wav), "-c:a", "libmp3lame", "-b:a", "192k",
        "-ar", str(SAMPLE_RATE), str(mp3)
    ])
    timeline = {
        "provider": "Fish Audio API",
        "model": MODEL,
        "reference_id": VOICE,
        "fps": FPS,
        "sample_rate": SAMPLE_RATE,
        "scene_count": len(timeline_scenes),
        "total_frames": total_frames,
        "duration_seconds": expected_duration,
        "master_audio_file": str(master_wav.relative_to(ROOT)),
        "scenes": timeline_scenes,
        "segments": [
            segment for item in timeline_scenes
            for segment in (item["presenter"], item["narration"]) if segment
        ]
    }
    timeline_path = OUT / "narration-timeline.json"
    timeline_path.write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {
        "provider": "Fish Audio API",
        "model": MODEL,
        "reference_id": VOICE,
        "status": "passed",
        "voice_track": "narrator",
        "scene_count": len(timeline_scenes),
        "presenter_room_segments": sum(1 for item in timeline_scenes if item["presenter"]),
        "narration_segments": sum(1 for item in timeline_scenes if item["narration"]),
        "segment_count": len(aligned_segments),
        "total_frames": total_frames,
        "fps": FPS,
        "duration_seconds": expected_duration,
        "sample_rate": SAMPLE_RATE,
        "master_wav": str(master_wav.relative_to(ROOT)),
        "master_mp3": str(mp3.relative_to(ROOT)),
        "timeline": str(timeline_path.relative_to(ROOT)),
        "sync_policy": "per-scene TTS; video frame count derived from the exact aligned audio segment duration"
    }
    (OUT / "fish-narration-metadata.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
