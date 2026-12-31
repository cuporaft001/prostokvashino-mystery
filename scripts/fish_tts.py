#!/usr/bin/env python3
"""Generate narrator and cast dialogue tracks with resumable, retry-safe Fish Audio requests."""
from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import subprocess
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "audio"
OUT.mkdir(parents=True, exist_ok=True)
API_KEY = os.environ.get("FISH_API_KEY", "").strip()
MODEL = os.environ.get("FISH_MODEL", "s3-pro-free").strip()
DEFAULT_VOICE_ID = "2270bb203a424d1881678ba5e4b82b54"
VOICE = os.environ.get("FISH_REFERENCE_ID", "").strip() or DEFAULT_VOICE_ID
MANIFEST = ROOT / "build" / "story-film" / "scene-manifest.json"
CAST_CONFIG = ROOT / "production" / "voice-cast.json"

FPS = 24
SAMPLE_RATE = 48000
CHUNK_LIMIT = 1100
MAX_ATTEMPTS = 6
TRANSIENT_HTTP_CODES = {408, 425, 429, 500, 502, 503, 504}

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

EMOTION_TAGS = {
    "neutral": "[neutral, natural conversational delivery]",
    "joy": "[happy, warmly excited, smiling voice]",
    "sad": "[sad, subdued, with a slight tremble]",
    "annoyed": "[dry, mildly annoyed, controlled delivery]",
    "fear": "[worried, tense, cautious, with short pauses]",
    "curious": "[curious, attentive, thoughtful intonation]",
    "surprise": "[surprised, quick intake of breath, rising intonation]",
    "concerned": "[concerned, gentle, emotionally restrained]",
    "laugh": "[laughing softly, cheerful and spontaneous]",
}

def run(args):
    subprocess.run(args, check=True)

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
    return re.sub(r"\\s+", " ", " ".join(clean)).strip()

def split_chunks(text: str, limit: int = CHUNK_LIMIT) -> list[str]:
    """Split text into smaller sentence-safe requests to reduce gateway timeouts."""
    sentences = re.split(r"(?<=[.!?…])\\s+(?=(?!\\[[^]]+\\]))", text)
    chunks = []
    current = ""
    for sentence in sentences:
        if len(current) + len(sentence) + 1 > limit and current:
            chunks.append(current.strip())
            current = ""
        current += (" " if current else "") + sentence
    if current.strip():
        chunks.append(current.strip())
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

def request_audio(chunk: str, reference_id: str, index: int, dest_dir: Path) -> Path:
    """Request a Fish Audio chunk with transient-error retries and validated local caching."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"part-{index:03d}.mp3"
    sidecar = dest_dir / f"part-{index:03d}.meta.json"
    request_fingerprint = hashlib.sha256(
        json.dumps({
            "text": chunk, "reference_id": reference_id, "model": MODEL,
            "format": "mp3", "bitrate": 192
        }, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()

    if dest.is_file() and dest.stat().st_size > 1000 and sidecar.is_file():
        try:
            cached = json.loads(sidecar.read_text(encoding="utf-8"))
            if cached.get("fingerprint") == request_fingerprint:
                print(f"FISH_CACHE_HIT {dest}")
                return dest
        except (OSError, json.JSONDecodeError):
            pass

    payload = {
        "text": chunk,
        "format": "mp3",
        "mp3_bitrate": 192,
        "reference_id": reference_id
    }
    for attempt in range(MAX_ATTEMPTS):
        request = Request(
            "https://api.fish.audio/v1/tts",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {API_KEY}",
                "Content-Type": "application/json",
                "model": MODEL,
                "User-Agent": "prostokvashino-mystery/2.0",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=300) as response:
                audio = response.read()
            if len(audio) < 1000:
                raise RuntimeError(f"Fish Audio returned unexpectedly small audio ({len(audio)} bytes)")
            temp = dest.with_suffix(".mp3.tmp")
            temp.write_bytes(audio)
            os.replace(temp, dest)
            side_tmp = sidecar.with_suffix(".json.tmp")
            side_tmp.write_text(json.dumps({
                "fingerprint": request_fingerprint,
                "reference_id": reference_id,
                "model": MODEL,
                "bytes": len(audio)
            }, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
            os.replace(side_tmp, sidecar)
            return dest
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:1200]
            if exc.code not in TRANSIENT_HTTP_CODES or attempt + 1 >= MAX_ATTEMPTS:
                raise RuntimeError(f"Fish Audio HTTP {exc.code}: {detail}") from exc
            retry_after = exc.headers.get("Retry-After")
            try:
                delay = min(90, max(2, int(retry_after))) if retry_after else min(60, 4 * (2 ** attempt))
            except (TypeError, ValueError):
                delay = min(60, 4 * (2 ** attempt))
            print(f"FISH_RETRY_HTTP status={exc.code} attempt={attempt + 1}/{MAX_ATTEMPTS} wait={delay}s")
            time.sleep(delay)
        except (URLError, TimeoutError, socket.timeout, ConnectionError) as exc:
            if attempt + 1 >= MAX_ATTEMPTS:
                raise RuntimeError(f"Fish Audio network retries exhausted for {dest.name}: {exc}") from exc
            delay = min(60, 4 * (2 ** attempt))
            print(f"FISH_RETRY_NETWORK attempt={attempt + 1}/{MAX_ATTEMPTS} wait={delay}s error={exc}")
            time.sleep(delay)
    raise RuntimeError(f"Fish Audio retries exhausted for {dest.name}")

def probe_duration(path: Path) -> float:
    result = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "json", str(path)
    ])
    return float(json.loads(result)["format"]["duration"])

def concat_wav(parts: list[Path], destination: Path, list_file: Path):
    if not parts:
        raise RuntimeError(f"No Fish Audio parts to concatenate for {destination.name}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    list_file.write_text(
        "".join(f"file '{path.resolve().as_posix()}'\\n" for path in parts),
        encoding="utf-8"
    )
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "concat", "-safe", "0", "-i", str(list_file),
        "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE),
        "-c:a", "pcm_s16le", str(destination)
    ])

def synthesize_segment(text: str, scene_index: int, kind: str, reference_id: str = VOICE,
                       cache_label: str | None = None) -> dict | None:
    normalized = normalize_narration(text or "")
    if not normalized:
        return None
    label = cache_label or f"scene-{scene_index + 1:03d}-{kind}"
    folder = OUT / "scene-audio" / label
    chunks = split_chunks(normalized)
    if not chunks:
        return None
    parts = [request_audio(chunk, reference_id, i + 1, folder) for i, chunk in enumerate(chunks)]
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
        "reference_id": reference_id
    }

def load_cast_ids():
    config = json.loads(CAST_CONFIG.read_text(encoding="utf-8"))
    ids = {}
    for role in config.get("roles", []):
        ids[role["role"]] = role["reference_id"]
    return ids

def main():
    if not API_KEY:
        raise SystemExit("FISH_API_KEY is missing from GitHub Actions secrets.")
    if not MANIFEST.is_file():
        raise SystemExit("Scene manifest is missing. Run scripts/build_story_film.py --prepare before Fish Audio.")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    scenes = manifest.get("scenes", [])
    if not scenes:
        raise SystemExit("Scene manifest contains no narration segments.")
    cast_ids = load_cast_ids()

    timeline_scenes = []
    aligned_segments = []
    for scene in scenes:
        index = int(scene["index"])
        presenter_segment = synthesize_segment(scene.get("presenter_room_line", ""), index, "presenter")
        dialogue_segments = []
        for line_index, line in enumerate(scene.get("dialogue", [])):
            role = line["voice_role"]
            reference_id = cast_ids.get(role)
            if not reference_id:
                raise RuntimeError(f"Character voice role '{role}' has no Fish Audio reference_id.")
            tag = EMOTION_TAGS.get(line.get("emotion", "neutral"), EMOTION_TAGS["neutral"])
            spoken = f"{tag} {line['text']}".strip()
            segment = synthesize_segment(
                spoken, index, "dialogue", reference_id=reference_id,
                cache_label=f"dialogue-scene-{index + 1:03d}-line-{line_index + 1:02d}-{role}"
            )
            if not segment:
                raise RuntimeError(f"Empty character dialogue in scene {index}, line {line_index}.")
            segment.update({
                "line_index": line_index,
                "speaker_actor_id": line["actor_id"],
                "speaker_role": role,
                "speaker_emotion": line.get("emotion", "neutral"),
                "speaker_action": line.get("action", "listen"),
                "text": line["text"]
            })
            dialogue_segments.append(segment)

        narration_segment = synthesize_segment(scene.get("main_narration", ""), index, "narration")
        scene_segments = [x for x in [presenter_segment] if x]
        scene_segments.extend(dialogue_segments)
        scene_segments.extend([x for x in [narration_segment] if x])
        if not scene_segments:
            raise RuntimeError(f"Scene {index} has no generated speech.")
        aligned_segments.extend(ROOT / item["audio_file"] for item in scene_segments)
        segment_frames = sum(int(item["frame_count"]) for item in scene_segments)
        timeline_scenes.append({
            "scene_index": index,
            "chapter": scene.get("chapter"),
            "title": scene.get("title"),
            "presenter": presenter_segment,
            "dialogue": dialogue_segments,
            "narration": narration_segment,
            "frame_count": segment_frames,
            "duration_seconds": segment_frames / FPS
        })
        print(json.dumps({
            "scene": index,
            "title": scene.get("title"),
            "presenter_seconds": presenter_segment["duration_seconds"] if presenter_segment else 0,
            "dialogue_lines": len(dialogue_segments),
            "dialogue_seconds": round(sum(x["duration_seconds"] for x in dialogue_segments), 3),
            "narration_seconds": narration_segment["duration_seconds"] if narration_segment else 0,
            "frames": segment_frames
        }, ensure_ascii=False))

    audio_dir = OUT / "aligned"
    audio_dir.mkdir(parents=True, exist_ok=True)
    master_wav = OUT / "narration-master.wav"
    concat_wav(aligned_segments, master_wav, audio_dir / "scene-segments.ffconcat")
    total_frames = sum(int(item["frame_count"]) for item in timeline_scenes)
    expected_duration = total_frames / FPS
    master_duration = probe_duration(master_wav)
    if abs(master_duration - expected_duration) > 0.08:
        raise RuntimeError(
            f"Master Fish Audio WAV duration {master_duration:.3f}s differs from frame timeline {expected_duration:.3f}s"
        )

    mp3 = OUT / "narration-ru.mp3"
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(master_wav), "-c:a", "libmp3lame", "-b:a", "192k",
        "-ar", str(SAMPLE_RATE), str(mp3)
    ])
    all_segments = [
        segment for item in timeline_scenes
        for segment in ([item["presenter"]] if item["presenter"] else [])
        + list(item["dialogue"])
        + ([item["narration"]] if item["narration"] else [])
    ]
    timeline = {
        "provider": "Fish Audio API",
        "model": MODEL,
        "reference_id": VOICE,
        "fps": FPS,
        "sample_rate": SAMPLE_RATE,
        "scene_count": len(timeline_scenes),
        "dialogue_segment_count": sum(len(x["dialogue"]) for x in timeline_scenes),
        "total_frames": total_frames,
        "duration_seconds": expected_duration,
        "master_audio_file": str(master_wav.relative_to(ROOT)),
        "scenes": timeline_scenes,
        "segments": all_segments
    }
    timeline_path = OUT / "narration-timeline.json"
    timeline_path.write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    summary = {
        "provider": "Fish Audio API",
        "model": MODEL,
        "reference_id": VOICE,
        "status": "passed",
        "voice_track": "narrator_plus_character_dialogue",
        "scene_count": len(timeline_scenes),
        "presenter_room_segments": sum(1 for item in timeline_scenes if item["presenter"]),
        "narration_segments": sum(1 for item in timeline_scenes if item["narration"]),
        "character_dialogue_segments": sum(len(item["dialogue"]) for item in timeline_scenes),
        "segment_count": len(aligned_segments),
        "total_frames": total_frames,
        "fps": FPS,
        "duration_seconds": expected_duration,
        "sample_rate": SAMPLE_RATE,
        "master_wav": str(master_wav.relative_to(ROOT)),
        "master_mp3": str(mp3.relative_to(ROOT)),
        "timeline": str(timeline_path.relative_to(ROOT)),
        "sync_policy": "all narrator and character segments are frame-counted from aligned Fish Audio WAVs in exact film order"
    }
    (OUT / "fish-narration-metadata.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False))

if __name__ == "__main__":
    main()
