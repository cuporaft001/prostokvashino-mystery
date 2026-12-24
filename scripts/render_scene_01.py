#!/usr/bin/env python3
"""Render an actual silent animated establishing shot from the authored SVG location plate."""
from pathlib import Path
import subprocess, json, shutil
import cairosvg

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"build/scenes/scene-01"
OUT.mkdir(parents=True,exist_ok=True)
svg=ROOT/"production/assets/locations/winter-village.svg"
png=OUT/"winter-village.png"
cairosvg.svg2png(url=str(svg),write_to=str(png),output_width=1920,output_height=1080)
video=OUT/"scene-01-winter-village-silent.mp4"
# Slow camera push-in plus three drifting snow planes. No voice/music: sound design is a later pass.
vf=("zoompan=z='min(zoom+0.00022,1.055)':d=600:s=1920x1080:fps=24:"
    "x='iw/2-(iw/zoom/2)+8*sin(on/95)':y='ih/2-(ih/zoom/2)':"
    "s=1920x1080,"
    "drawbox=x=0:y=0:w=iw:h=ih:color=0x10233a@0.07:t=fill,"
    "noise=alls=3:allf=t+u,format=yuv420p")
snow=("nullsrc=s=1920x1080:r=24:d=25,geq="
      "lum='if(lt(random(1)*100,0.10),255,0)':"
      "cb='128':cr='128',boxblur=1:1,format=gray")
cmd=["ffmpeg","-hide_banner","-loglevel","error","-y","-loop","1","-i",str(png),
     "-f","lavfi","-i", "color=c=black:s=1920x1080:r=24:d=25",
     "-filter_complex",
     "[0:v]"+vf+"[bg];"
     "[1:v]geq=lum='if(lt(random(1)*100,0.16),255,0)':cb=128:cr=128,"
     "gblur=sigma=1.2,format=gray,scale=1920:1080[snow];"
     "[bg][snow]blend=all_mode=screen:all_opacity=0.28,format=yuv420p[v]",
     "-map","[v]","-t","25","-an","-c:v","libx264","-preset","veryfast",
     "-crf","19","-movflags","+faststart",str(video)]
subprocess.run(cmd,check=True)
probe=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration,size",
                      "-show_entries","stream=codec_name,width,height,r_frame_rate",
                      "-of","json",str(video)],check=True,capture_output=True,text=True)
meta=json.loads(probe.stdout)
assert int(meta["streams"][0]["width"])==1920 and int(meta["streams"][0]["height"])==1080
assert abs(float(meta["format"]["duration"])-25)<0.2
(OUT/"validation.json").write_text(json.dumps({"status":"passed","audio":"intentionally omitted",
 "source":str(svg.relative_to(ROOT)),"ffprobe":meta},ensure_ascii=False,indent=2))
print(json.dumps({"video":str(video),"validation":str(OUT/"validation.json"),"ffprobe":meta},ensure_ascii=False))
