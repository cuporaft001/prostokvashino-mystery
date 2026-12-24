#!/usr/bin/env python3
from pathlib import Path
import os, json, time
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"build/trailer"
OUT.mkdir(parents=True,exist_ok=True)
text=(ROOT/"production/trailer-narration.txt").read_text(encoding="utf-8").strip()
key=os.environ.get("FISH_API_KEY","").strip()
if not key: raise SystemExit("FISH_API_KEY is missing")
voice=os.environ.get("FISH_REFERENCE_ID","").strip() or "2270bb203a424d1881678ba5e4b82b54"
model=os.environ.get("FISH_MODEL","s3-pro-free")
payload={"text":text,"format":"mp3","mp3_bitrate":192,"reference_id":voice}
req=Request("https://api.fish.audio/v1/tts",data=json.dumps(payload,ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","model":model,"User-Agent":"prostokvashino-trailer/1.0"},method="POST")
for attempt in range(4):
 try:
  with urlopen(req,timeout=240) as r: data=r.read()
  if len(data)<1000: raise RuntimeError("Fish Audio returned an unexpectedly small audio file")
  (OUT/"narration.mp3").write_bytes(data)
  break
 except HTTPError as e:
  detail=e.read().decode("utf-8","replace")[:1000]
  if e.code==429 and attempt<3: time.sleep(2**(attempt+1)); continue
  raise RuntimeError(f"Fish Audio HTTP {e.code}: {detail}") from e
 except URLError:
  if attempt<3: time.sleep(2**(attempt+1)); continue
  raise
print("Fish Audio narration saved:",OUT/"narration.mp3",len(data),"bytes")
