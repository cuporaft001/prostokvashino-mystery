#!/usr/bin/env python3
"""Download, retry and permanently cache expiring Pikaso source media used by the documentary build."""
from __future__ import annotations
import hashlib, json, re, subprocess, time
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "scripts" / "build-documentary.sh"
OUT = ROOT / "production" / "assets" / "documentary-source"
OUT.mkdir(parents=True, exist_ok=True)
source = BUILD.read_text(encoding="utf-8")
urls = re.findall(r'"(https://pikaso\.cdnpk\.net/private/production/[^"]+)"', source)
image_names = ["village","empty_room","staff","forest","post_office","empty_chairs","multiverse","snow_maiden","traveler","energy","blizzard","memory","footprints","mailbox","animal_friends","boy_from_behind","frozen_energy","bicycle","aurora","empty_bowls"]
video_names = ["ai-anomaly","ai-fracture","intro"]
if len(urls) != 23:
    raise SystemExit(f"Expected 23 Pikaso URLs, found {len(urls)}")
names = [n + ".png" for n in image_names] + [n + ".mp4" for n in video_names]
manifest = {"source_script":"scripts/build-documentary.sh","assets":[],"failures":[]}
for index, (url, name) in enumerate(zip(urls, names), 1):
    dest = OUT / name
    if not dest.exists() or dest.stat().st_size < 1024:
        last = None
        for attempt in range(6):
            headers = [
                {"User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"},
                {"User-Agent":"curl/8.5.0"},
                {},
            ][attempt % 3]
            try:
                with urlopen(Request(url, headers=headers), timeout=180) as response:
                    data = response.read()
                if len(data) < 1024:
                    raise RuntimeError(f"short download: {len(data)} bytes")
                if name.endswith(".png") and not data.startswith(b"\x89PNG\r\n\x1a\n"):
                    raise RuntimeError("download is not a PNG")
                if name.endswith(".mp4") and b"ftyp" not in data[:64]:
                    raise RuntimeError("download is not an MP4")
                dest.write_bytes(data)
                last = None
                break
            except Exception as exc:
                last = exc
                time.sleep(2 ** min(attempt, 3))
        if last:
            manifest["failures"].append({"file":name,"error":str(last),"url":url})
            print(f"FAILED {name}: {last}")
            continue
    data = dest.read_bytes()
    duration = None
    if name.endswith(".mp4"):
        probe = subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",str(dest)],capture_output=True,text=True)
        if probe.returncode or not probe.stdout.strip():
            manifest["failures"].append({"file":name,"error":"ffprobe rejected the downloaded MP4","url":url})
            continue
        duration = float(probe.stdout.strip())
    manifest["assets"].append({"file":name,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),"duration_seconds":duration})
    print(f"[{index}/23] verified {name}: {len(data)} bytes")
(OUT / "manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(f"Saved and verified {len(manifest['assets'])}/23 assets; failures={len(manifest['failures'])}")
