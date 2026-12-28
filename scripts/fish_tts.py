#!/usr/bin/env python3
"""Generate the Russian documentary narration with the project's Fish Audio REST API key."""
from __future__ import annotations
import json
import os
import re
import sys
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

TEXT = normalize_narration(SCRIPT.read_text(encoding="utf-8"))
if not TEXT:
    raise SystemExit("Narration script is empty.")

def split_chunks(text: str, limit: int = 2200):
    # Keep performance cues attached to the sentence which follows them.
    sentences = re.split(r"(?<=[.!?…])\s+(?=(?!\[[^]]+\]))", text)
    chunks, current = [], ""
    for sentence in sentences:
        if len(current) + len(sentence) + 1 > limit and current:
            chunks.append(current.strip())
            current = ""
        current += (" " if current else "") + sentence
    if current.strip():
        chunks.append(current.strip())
    return chunks

def request_audio(chunk: str, index: int) -> Path:
    payload = {"text": chunk, "format": "mp3", "mp3_bitrate": 192, "reference_id": VOICE}
    req = Request(
        "https://api.fish.audio/v1/tts",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
            "model": MODEL,
            "User-Agent": "prostokvashino-mystery/1.1",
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
                time.sleep(2 ** (attempt + 1))
                continue
            raise RuntimeError(f"Fish Audio HTTP {e.code}: {detail}") from e
        except URLError:
            if attempt < 3:
                time.sleep(2 ** (attempt + 1))
                continue
            raise
    raise RuntimeError("Fish Audio narration generation failed")

chunks = split_chunks(TEXT)
if not chunks:
    raise SystemExit("No narration chunks were created.")
parts = [request_audio(chunk, i + 1) for i, chunk in enumerate(chunks)]
concat = OUT / "concat.txt"
concat.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
metadata = {
    "provider": "Fish Audio API",
    "model": MODEL,
    "reference_id": VOICE,
    "chunk_count": len(parts),
    "characters": len(TEXT),
    "performance_cues_preserved": True,
    "chunks": [p.name for p in parts],
}
(OUT / "fish-narration-metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(metadata, ensure_ascii=False))
