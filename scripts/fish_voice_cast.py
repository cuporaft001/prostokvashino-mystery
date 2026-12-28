#!/usr/bin/env python3
"""Resolve distinct licensed Russian Fish Audio voices and generate audition clips."""
from __future__ import annotations
import json, os, re, sys, time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "production" / "voice-cast.json"
OUT = ROOT / "build" / "audio" / "fish-voice-cast"
OUT.mkdir(parents=True, exist_ok=True)
API_KEY = os.environ.get("FISH_API_KEY", "").strip()
MODEL = os.environ.get("FISH_MODEL", "s3-pro-free").strip()
DEFAULT_VOICE_ID = "2270bb203a424d1881678ba5e4b82b54"
PRESENTER_VOICE_ID = os.environ.get("FISH_REFERENCE_ID", "").strip() or DEFAULT_VOICE_ID

def json_request(url: str):
    req = Request(url, headers={"Authorization": f"Bearer {API_KEY}", "Accept": "application/json",
                                "User-Agent": "prostokvashino-mystery/1.1"})
    with urlopen(req, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))

def speech(text: str, reference_id, path: Path):
    payload = {"text": text, "reference_id": reference_id, "format": "mp3", "mp3_bitrate": 192}
    req = Request("https://api.fish.audio/v1/tts",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json",
                 "model": MODEL, "User-Agent": "prostokvashino-mystery/1.1"}, method="POST")
    for attempt in range(4):
        try:
            with urlopen(req, timeout=180) as response:
                audio = response.read()
            if len(audio) < 1000:
                raise RuntimeError(f"Unexpectedly short Fish Audio response ({len(audio)} bytes)")
            path.write_bytes(audio)
            return
        except HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:1000]
            if exc.code == 429 and attempt < 3:
                time.sleep(2 ** (attempt + 1)); continue
            raise RuntimeError(f"Fish Audio TTS HTTP {exc.code}: {body}") from exc
        except URLError:
            if attempt < 3:
                time.sleep(2 ** (attempt + 1)); continue
            raise
    raise RuntimeError("Fish Audio TTS audition failed")

def tags_for(v):
    raw = v.get("tags") or []
    if isinstance(raw, str):
        raw = [raw]
    return {str(x).lower().replace("-", "_").replace(" ", "_") for x in raw}

def rank_voice(v, role):
    tags = tags_for(v)
    text = " ".join([str(v.get("title","")), str(v.get("description",""))]).lower()
    gender = role["gender"]
    score = 0
    if gender in tags: score += 12
    elif gender in text: score += 4
    else: return -1000
    age_tags = set(role.get("age", []))
    score += 5 * len(tags & age_tags)
    for word in role.get("tags", []):
        word = word.lower().replace(" ", "_")
        if word in tags: score += 3
        elif word.replace("_", " ") in text: score += 1
    score += min(5, int((v.get("task_count") or 0) / 100000))
    score += min(3, int((v.get("like_count") or 0) / 1000))
    return score

def main():
    report = {"provider":"Fish Audio API","model":MODEL,
              "policy":"Only public Russian-language voices with licensed=true; no original cartoon actor cloning.",
              "roles":[],"dialogue_audition":None}
    if not API_KEY:
        report.update(status="skipped", reason="FISH_API_KEY is absent; the main narration step will report its own configuration failure.")
        (OUT/"voice-cast.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
        print(json.dumps(report,ensure_ascii=False))
        return 0
    try:
        # Fish Audio public voice directory. Language filtering and license metadata
        # are returned by GET /model; ids are the reference_id values used by /v1/tts.
        query = urlencode({"language":"ru","licensed":"true","sort_by":"score","page_size":100,"page_number":1})
        page = json_request("https://api.fish.audio/model?" + query)
        voices = [v for v in page.get("items",[])
                  if v.get("state") in (None,"trained") and v.get("licensed") is True
                  and "ru" in [str(x).lower() for x in (v.get("languages") or [])]]
        selected = []
        # The main host uses the established project voice; the rest are selected
        # from distinct, licensed public Russian catalog voices.
        presenter_meta = None
        try:
            presenter_meta = json_request("https://api.fish.audio/model/" + PRESENTER_VOICE_ID)
        except Exception:
            pass
        selected.append({"role":"hooded_presenter","reference_id":PRESENTER_VOICE_ID,
                         "title":(presenter_meta or {}).get("title","Project narrator voice"),
                         "source":"existing_project_reference"})
        used = {PRESENTER_VOICE_ID}
        for role in json.loads(CONFIG.read_text(encoding="utf-8"))["roles"]:
            if role["role"] == "hooded_presenter":
                continue
            ranked = sorted(((rank_voice(v, role),v) for v in voices
                             if str(v.get("_id") or v.get("id") or "") not in used),
                            key=lambda pair: pair[0], reverse=True)
            if not ranked or ranked[0][0] < 0:
                selected.append({"role":role["role"],"status":"no_distinct_licensed_voice_found"})
                continue
            score, voice = ranked[0]
            vid = str(voice.get("_id") or voice.get("id"))
            used.add(vid)
            selected.append({"role":role["role"],"reference_id":vid,
                             "title":voice.get("title","Unknown Fish Audio voice"),
                             "description":voice.get("description",""),
                             "tags":voice.get("tags",[]),"score":score,
                             "licensed":True,"source":"fish_audio_licensed_public_catalog"})
        config_roles = {r["role"]:r for r in json.loads(CONFIG.read_text(encoding="utf-8"))["roles"]}
        successful = []
        for item in selected:
            role = item["role"]
            if not item.get("reference_id"):
                continue
            sample_text = config_roles[role]["sample"] if role in config_roles else (
                "Есть истории, в которых важнее всего то, что осталось между строк."
            )
            direction = config_roles.get(role,{}).get("direction","")
            out = OUT / f"{role}.mp3"
            speech(f"[{direction}] {sample_text}", item["reference_id"], out)
            item["audition_file"] = out.name
            successful.append(item)
        report.update(status="auditions_generated" if successful else "no_eligible_voices",
                      licensed_russian_catalog_count=len(voices),roles=selected,
                      audition_count=len(successful))
        # One continuous dialogue audition, with each character assigned a different
        # Fish Audio speaker slot. This exercises the API's native multi-speaker path.
        dialogue_roles = ["hooded_presenter","fyodor","matroskin","sharik","pechkin","ded_moroz","snegurochka"]
        by_role = {x["role"]:x for x in selected if x.get("reference_id")}
        ordered = [role for role in dialogue_roles if role in by_role]
        if len(ordered) >= 3:
            lines = []
            refs = []
            for slot, role in enumerate(ordered):
                refs.append(by_role[role]["reference_id"])
                line = config_roles[role]["sample"]
                lines.append(f"<|speaker:{slot}|>{line}")
            multi_path = OUT / "multi-speaker-dialogue-audition.mp3"
            try:
                speech("\n".join(lines), refs, multi_path)
                report["dialogue_audition"] = {"status":"generated","file":multi_path.name,
                                               "speaker_order":ordered}
            except Exception as exc:
                report["dialogue_audition"] = {"status":"failed","reason":str(exc)}
        else:
            report["dialogue_audition"] = {"status":"skipped","reason":"Fewer than three distinct Russian voice IDs were eligible."}
    except Exception as exc:
        report.update(status="catalog_or_tts_error",reason=str(exc))
        # Do not let an optional character-casting query block the main narrator.
        (OUT/"voice-cast.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
        print(json.dumps(report,ensure_ascii=False))
        return 0
    (OUT/"voice-cast.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(report,ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
