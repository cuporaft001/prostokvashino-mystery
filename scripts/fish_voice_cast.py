#!/usr/bin/env python3
"""Generate emotional audition clips for the user-supplied Fish Audio character cast."""
from __future__ import annotations
import json, os, time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "production" / "voice-cast.json"
OUT = ROOT / "build" / "audio" / "fish-voice-cast"
OUT.mkdir(parents=True, exist_ok=True)
API_KEY = os.environ.get("FISH_API_KEY", "").strip()
MODEL = os.environ.get("FISH_MODEL", "s3-pro-free").strip()

def synthesize(text: str, reference_id: str, dest: Path):
    payload = {"text": text, "reference_id": reference_id, "format": "mp3", "mp3_bitrate": 192}
    for attempt in range(4):
        req = Request(
            "https://api.fish.audio/v1/tts",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {API_KEY}",
                "Content-Type": "application/json",
                "model": MODEL,
                "User-Agent": "prostokvashino-mystery/1.2",
            },
            method="POST",
        )
        try:
            with urlopen(req, timeout=180) as response:
                audio = response.read()
            if len(audio) < 1000:
                raise RuntimeError(f"Fish Audio returned only {len(audio)} bytes for {dest.name}")
            dest.write_bytes(audio)
            return len(audio)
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
    raise RuntimeError("Fish Audio request retries exhausted")

def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    roles = config.get("roles", [])
    emotions = config.get("emotion_presets", [])
    report = {
        "provider": "Fish Audio API",
        "model": MODEL,
        "status": "skipped" if not API_KEY else "running",
        "voice_source": "user_supplied_reference_ids",
        "emotion_presets": [x["name"] for x in emotions],
        "roles": [],
        "generated_count": 0,
        "failed_count": 0,
    }
    if not API_KEY:
        report["reason"] = "FISH_API_KEY is absent; no audio requests were made."
        (OUT / "voice-cast.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps(report, ensure_ascii=False))
        return 0

    for role in roles:
        item = {
            "role": role["role"],
            "label": role["label"],
            "reference_id": role["reference_id"],
            "emotion_samples": [],
        }
        for emotion in emotions:
            filename = f'{role["role"]}__{emotion["name"]}.mp3'
            dest = OUT / filename
            # Performance direction is sent inline to Fish Audio; the sample line remains
            # character-specific and is not replaced with a generic catalogue voice.
            spoken_text = f'{emotion["tag"]} {role["sample"]}'
            try:
                size = synthesize(spoken_text, role["reference_id"], dest)
                item["emotion_samples"].append({
                    "emotion": emotion["name"],
                    "file": filename,
                    "bytes": size,
                    "status": "generated",
                })
                report["generated_count"] += 1
            except Exception as exc:
                item["emotion_samples"].append({
                    "emotion": emotion["name"],
                    "file": filename,
                    "status": "failed",
                    "error": str(exc),
                })
                report["failed_count"] += 1
        report["roles"].append(item)

    report["status"] = "passed" if report["generated_count"] and not report["failed_count"] else (
        "partial" if report["generated_count"] else "failed"
    )
    (OUT / "voice-cast.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    if report["generated_count"] == 0:
        raise SystemExit("No Fish Audio character emotion samples were generated.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
