#!/usr/bin/env python3
"""Rescue expiring documentary media, verify downloads, and create clearly marked local fallbacks for blocked URLs."""
from __future__ import annotations
import hashlib, json, re, shutil, subprocess, time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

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
    fallback = None
    if not dest.exists() or dest.stat().st_size < 1024:
        last = None
        for attempt in range(6):
            headers = [
                {"User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"},
                {"User-Agent":"curl/8.5.0"},
                {},
            ][attempt % 3]
            try:
                with urlopen(Request(url, headers=headers), timeout=120) as response:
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
                if isinstance(exc, HTTPError) and exc.code in (403, 404):
                    break
                time.sleep(2 ** min(attempt, 3))
        if last:
            manifest["failures"].append({"file":name,"error":str(last)})
            print(f"ORIGINAL LINK BLOCKED {name}: {last}")
            if name == "forest.png":
                import cairosvg
                cairosvg.svg2png(url=str(ROOT/"production/assets/locations/anomaly-forest.svg"),write_to=str(dest),output_width=1600,output_height=900)
                fallback = "production/assets/locations/anomaly-forest.svg"
            elif name == "post_office.png":
                import cairosvg
                cairosvg.svg2png(url=str(ROOT/"production/assets/locations/post-office.svg"),write_to=str(dest),output_width=1600,output_height=900)
                fallback = "production/assets/locations/post-office.svg"
            elif name == "memory.png":
                shutil.copy2(OUT/"empty_chairs.png",dest)
                fallback = "production/assets/documentary-source/empty_chairs.png"
            elif name == "intro.mp4":
                still = OUT/"village.png"
                subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-loop","1","-i",str(still),"-vf","scale=1600:900:force_original_aspect_ratio=increase,crop=1600:900,zoompan=z='min(zoom+0.00025,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=240:s=1280x720:fps=24,format=yuv420p","-frames:v","240","-an","-c:v","libx264","-preset","veryfast","-crf","23",str(dest)],check=True)
                fallback = "production/assets/documentary-source/village.png (10-second animated reconstruction)"
            else:
                raise RuntimeError(f"No approved fallback for {name}: {last}")
    data = dest.read_bytes()
    duration = None
    if name.endswith(".mp4"):
        probe = subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",str(dest)],capture_output=True,text=True)
        if probe.returncode or not probe.stdout.strip():
            raise RuntimeError(f"Invalid MP4 after rescue: {name}: {probe.stderr}")
        duration = float(probe.stdout.strip())
    entry = {"file":name,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),"duration_seconds":duration}
    if fallback:
        entry["fallback_from"] = fallback
    manifest["assets"].append(entry)
    print(f"[{index}/23] verified {name}: {len(data)} bytes" + (f" (fallback: {fallback})" if fallback else ""))
(OUT / "manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(f"Saved and verified {len(manifest['assets'])}/23 assets; original links blocked={len(manifest['failures'])}")
