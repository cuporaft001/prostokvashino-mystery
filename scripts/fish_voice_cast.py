#!/usr/bin/env python3
"""Generate or reuse Fish Audio character emotion audition clips using supplied voice IDs."""
from __future__ import annotations

import json
import os
import socket
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "production" / "voice-cast.json"
OUT = ROOT / "build" / "audio" / "fish-voice-cast"
OUT.mkdir(parents=True, exist_ok=True)
API_KEY = os.environ.get("FISH_API_KEY", "").strip()
MODEL = os.environ.get("FISH_MODEL", "s3-pro-free").strip()
MAX_ATTEMPTS = 6
TRANSIENT_HTTP_CODES = {408, 425, 429, 500, 502, 503, 504}


def synthesize(text: str, reference_id: str, dest: Path):
    payload = {"text": text, "reference_id": reference_id, "format": "mp3", "mp3_bitrate": 192}
    for attempt in range(MAX_ATTEMPTS):
        req = Request(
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
            with urlopen(req, timeout=300) as response:
                audio = response.read()
            if len(audio) < 1000:
                raise RuntimeError(f"Fish Audio returned only {len(audio)} bytes for {dest.name}")
            temp = dest.with_suffix(".mp3.tmp")
            temp.write_bytes(audio)
            os.replace(temp, dest)
            return len(audio)
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:1200]
            if exc.code not in TRANSIENT_HTTP_CODES or attempt + 1 >= MAX_ATTEMPTS:
                raise RuntimeError(f"Fish Audio HTTP {exc.code}: {detail}") from exc
            retry_after = exc.headers.get("Retry-After")
            try:
                delay = min(90, max(2, int(retry_after))) if retry_after else min(60, 4 * (2 ** attempt))
            except (TypeError, ValueError):
                delay = min(60, 4 * (2 ** attempt))
            print(f"FISH_AUDITION_RETRY status={exc.code} attempt={attempt + 1}/{MAX_ATTEMPTS} wait={delay}s")
            time.sleep(delay)
        except (URLError, TimeoutError, socket.timeout, ConnectionError) as exc:
            if attempt + 1 >= MAX_ATTEMPTS:
                raise RuntimeError(f"Fish Audio network retries exhausted for {dest.name}: {exc}") from exc
            delay = min(60, 4 * (2 ** attempt))
            print(f"FISH_AUDITION_RETRY_NETWORK attempt={attempt + 1}/{MAX_ATTEMPTS} wait={delay}s error={exc}")
            time.sleep(delay)
    raise RuntimeError(f"Fish Audio audition retries exhausted for {dest.name}")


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
        "cached_count": 0,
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
            try:
                if dest.is_file() and dest.stat().st_size > 1000:
                    size = dest.stat().st_size
                    status = "cached"
                    report["cached_count"] += 1
                else:
                    spoken_text = f'{emotion["tag"]} {role["sample"]}'
                    size = synthesize(spoken_text, role["reference_id"], dest)
                    status = "generated"
                    report["generated_count"] += 1
                item["emotion_samples"].append({
                    "emotion": emotion["name"],
                    "file": filename,
                    "bytes": size,
                    "status": status,
                })
            except Exception as exc:
                item["emotion_samples"].append({
                    "emotion": emotion["name"],
                    "file": filename,
                    "status": "failed",
                    "error": str(exc),
                })
                report["failed_count"] += 1
        report["roles"].append(item)

    total = report["generated_count"] + report["cached_count"]
    expected = len(roles) * len(emotions)
    report["status"] = "passed" if total == expected and not report["failed_count"] else (
        "partial" if total else "failed"
    )
    report["expected_count"] = expected
    (OUT / "voice-cast.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    if total == 0:
        raise SystemExit("No Fish Audio character emotion samples were generated or reused.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
