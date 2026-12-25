#!/usr/bin/env python3
"""Generate Russian narration with Fish Audio REST API.

Required env: FISH_API_KEY
Optional env: FISH_REFERENCE_ID (overrides the selected public Russian narrator)
Optional env: FISH_MODEL (default s3-pro; use s3-pro-free for fair-use testing)
"""
from __future__ import annotations
import os, re, sys, json, time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "production" / "narration-ru.txt"
OUT = ROOT / "build" / "audio"
OUT.mkdir(parents=True, exist_ok=True)
API_KEY = os.environ.get("FISH_API_KEY", "").strip()
if not API_KEY:
    raise SystemExit("FISH_API_KEY is missing. Add it as a GitHub Actions secret.")
MODEL = os.environ.get("FISH_MODEL", "s3-pro")
# Selected Fish Audio public voice: Инциденты 2.0 (RU, male, middle-aged,
# deep/low, serious, authoritative, cinematic narration).
DEFAULT_VOICE_ID = "2270bb203a424d1881678ba5e4b82b54"
VOICE = os.environ.get("FISH_REFERENCE_ID", "").strip() or DEFAULT_VOICE_ID

raw = SCRIPT.read_text(encoding="utf-8")
# Remove only explicit metadata headings; never blindly discard the first narration line.
lines = raw.splitlines()
if lines and (lines[0].lstrip().startswith("#") or lines[0].strip().upper() in {
    "ТАЙНА ПРОСТОКВАШИНО: ЦЕНА ЧУДА",
    "ТАЙНА ПРОСТОКВАШИНО",
}):
    lines = lines[1:]
# A descriptive subtitle directly under a known title is metadata, not narration.
if lines and lines[0].strip().lower().startswith(("документальное расследование", "полнометражная версия")):
    lines = lines[1:]
clean = []
for line in lines:
    line = line.strip()
    if not line or (line.startswith("[") and line.endswith("]")):
        continue
    clean.append(line)
text = re.sub(r"\s+", " ", " ".join(clean)).strip()
if not text:
    raise SystemExit("Narration script is empty.")

# Conservative chunks keep requests predictable; split at sentence boundaries.
sentences = re.split(r"(?<=[.!?…])\s+", text)
chunks, current = [], ""
for sentence in sentences:
    if len(current) + len(sentence) + 1 > 2200 and current:
        chunks.append(current.strip())
        current = ""
    current += (" " if current else "") + sentence
if current.strip():
    chunks.append(current.strip())

def request_audio(chunk: str, index: int) -> Path:
    payload = {"text": chunk, "format": "mp3", "mp3_bitrate": 192, "reference_id": VOICE}
    req = Request(
        "https://api.fish.audio/v1/tts",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
            "model": MODEL,
            "User-Agent": "prostokvashino-mystery/1.0",
        },
        method="POST",
    )
    dest = OUT / f"part-{index:03d}.mp3"
    for attempt in range(4):
        try:
            with urlopen(req, timeout=180) as response:
                audio = response.read()
            if len(audio) < 1000:
                raise RuntimeError(f"Fish Audio returned unexpectedly small audio ({len(audio)} bytes)")
            dest.write_bytes(audio)
            return dest
        except HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:1200]
            if e.code == 429 and attempt < 3:
                time.sleep(2 ** (attempt + 1)); continue
            raise RuntimeError(f"Fish Audio HTTP {e.code}: {detail}") from e
        except URLError as e:
            if attempt < 3:
                time.sleep(2 ** (attempt + 1)); continue
            raise
    raise RuntimeError("Audio generation failed")

parts = [request_audio(chunk, i + 1) for i, chunk in enumerate(chunks)]
concat = OUT / "concat.txt"
concat.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
print(f"Generated {len(parts)} narration segments with {MODEL}; voice={VOICE}.")
print(f"Segments: {OUT}")
