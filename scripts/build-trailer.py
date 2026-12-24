#!/usr/bin/env python3
from pathlib import Path
import subprocess, math, json, shutil
import cairosvg

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"build/trailer"; FRAMES=OUT/"frames"; CLIPS=OUT/"clips"
FRAMES.mkdir(parents=True,exist_ok=True); CLIPS.mkdir(parents=True,exist_ok=True)
W,H=1920,1080
# Original vector artwork: drawn from geometric forms, not stock photos or generated video.
scenes=[
("ПРОСТОКВАШИНО","Деревня, в которой нарушаются законы реальности","village"),
("АНОМАЛЬНАЯ ЗОНА","За знакомыми окнами скрывается неизвестная энергия","anomaly"),
("ПОТЕРЯ","Два пустых места. Одна жизнь, которую уже не вернуть.","loss"),
("РАЗЛОМ","Эксперимент открывает дверь в другие вселенные","portal"),
("МУЛЬТИВСЕЛЕННАЯ","Другие версии. Другие судьбы. Другие Фёдоры.","worlds"),
("ДЕД МОРОЗ","Мальчик становится хранителем чужих желаний","staff"),
("ЦЕНА ЧУДА","Сила спасает миры — и разрушает родной дом","price"),
("СНЕГУРОЧКА","Созданная из энергии, рождённая из одиночества","snow"),
]
def svg_scene(i,title,sub,kind):
 bg="#101b29"; ink="#e8dfc9"; gold="#c7a46a"; cyan="#79c8d4"; red="#9c5e53"
 art=""
 if kind=="village":
  art=f'<path d="M170 730 L170 520 L420 340 L670 520 L670 760Z" fill="#354b55" stroke="{ink}" stroke-width="8"/><path d="M560 760 L560 470 L820 280 L1080 470 L1080 760Z" fill="#293d4b" stroke="{ink}" stroke-width="8"/><path d="M1050 760 L1050 550 L1280 390 L1510 550 L1510 760Z" fill="#354b55" stroke="{ink}" stroke-width="8"/><g fill="{gold}"><rect x="310" y="550" width="100" height="120"/><rect x="700" y="520" width="110" height="130"/><rect x="1190" y="590" width="100" height="100"/></g><path d="M0 780 Q450 710 900 800 T1920 760" fill="none" stroke="{cyan}" stroke-width="7"/>'
 elif kind=="anomaly":
  art=f'<circle cx="960" cy="520" r="260" fill="none" stroke="{cyan}" stroke-width="5" opacity=".8"/><circle cx="960" cy="520" r="190" fill="none" stroke="{gold}" stroke-width="3"/><path d="M960 170 L1000 420 L1240 520 L1000 610 L960 870 L910 610 L680 520 L910 420Z" fill="{cyan}" opacity=".22" stroke="{cyan}" stroke-width="5"/><path d="M180 800 Q500 650 750 800 M1170 800 Q1440 650 1740 800" fill="none" stroke="{ink}" stroke-width="7"/>'
 elif kind=="loss":
  art=f'<path d="M500 760 L500 500 Q500 420 580 420 Q660 420 660 500 L660 760 M1260 760 L1260 500 Q1260 420 1340 420 Q1420 420 1420 500 L1420 760" fill="none" stroke="{ink}" stroke-width="18" opacity=".45"/><path d="M260 790 H1660" stroke="{gold}" stroke-width="5"/><circle cx="960" cy="470" r="90" fill="none" stroke="{cyan}" stroke-width="5"/>'
 elif kind=="portal":
  art=f'<path d="M960 180 C600 250 640 820 960 900 C1280 820 1320 250 960 180Z" fill="#1e3c50" stroke="{cyan}" stroke-width="12"/><path d="M960 260 C720 330 760 760 960 820 C1160 760 1200 330 960 260Z" fill="#111923" stroke="{gold}" stroke-width="6"/><path d="M960 320 L910 510 L1010 510 L940 720" stroke="{cyan}" stroke-width="18" fill="none"/>'
 elif kind=="worlds":
  art="".join(f'<circle cx="{x}" cy="{y}" r="120" fill="#203747" stroke="{c}" stroke-width="7"/><path d="M{x-75} {y+45} L{x-75} {y-20} L{x} {y-85} L{x+75} {y-20} L{x+75} {y+45}Z" fill="#52616a" stroke="#e8dfc9" stroke-width="4"/>' for x,y,c in [(520,500,cyan),(960,420,gold),(1400,530,red)])
 elif kind=="staff":
  art=f'<path d="M960 820 Q840 620 960 360 Q1080 160 960 120" stroke="{gold}" stroke-width="28" fill="none"/><circle cx="960" cy="170" r="82" fill="{cyan}" opacity=".8"/><path d="M960 240 L960 820" stroke="{ink}" stroke-width="8"/><circle cx="960" cy="520" r="220" fill="none" stroke="{cyan}" stroke-width="3" opacity=".5"/>'
 elif kind=="price":
  art=f'<path d="M280 780 L650 420 L900 700 L1180 350 L1640 790" stroke="{red}" stroke-width="12" fill="none"/><path d="M360 800 Q960 670 1560 800" stroke="{gold}" stroke-width="6" fill="none"/><circle cx="960" cy="490" r="150" fill="none" stroke="{cyan}" stroke-width="5" opacity=".6"/>'
 elif kind=="snow":
  art="".join(f'<path d="M{x} {y-95} V{y+95} M{x-82} {y-48} L{x+82} {y+48} M{x-82} {y+48} L{x+82} {y-48}" stroke="#8bd4e3" stroke-width="7"/>' for x,y in [(560,470),(960,560),(1360,450)])
  art+=f'<circle cx="960" cy="500" r="190" fill="none" stroke="{gold}" stroke-width="4"/>'
 return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
 <defs><linearGradient id="g" x2="0" y2="1"><stop stop-color="#1c2b3b"/><stop offset="1" stop-color="{bg}"/></linearGradient></defs>
 <rect width="100%" height="100%" fill="url(#g)"/>
 <g opacity=".17" fill="{ink}">{"".join(f'<circle cx="{(j*173)%1900}" cy="{(j*97)%700+40}" r="3"/>' for j in range(40))}</g>
 {art}
 <rect x="100" y="90" width="1720" height="900" fill="none" stroke="{gold}" stroke-opacity=".35" stroke-width="2"/>
 <text x="140" y="150" fill="{gold}" font-family="DejaVu Sans" font-size="25" letter-spacing="8">ДОКУМЕНТАЛЬНОЕ РАССЛЕДОВАНИЕ</text>
 <text x="140" y="900" fill="{ink}" font-family="DejaVu Sans" font-size="64" font-weight="bold">{title}</text>
 <text x="144" y="958" fill="#b9c7ce" font-family="DejaVu Sans" font-size="30">{sub}</text>
 </svg>'''
for i,(title,sub,kind) in enumerate(scenes):
 cairosvg.svg2png(bytestring=svg_scene(i,title,sub,kind).encode(),write_to=str(FRAMES/f"{i:02d}.png"))
# Fast editorial montage: 8 illustrated cards, slow camera moves, hard cuts and short dissolves.
for i in range(len(scenes)):
 src=FRAMES/f"{i:02d}.png"; dst=CLIPS/f"{i:02d}.mp4"
 # 7.5 sec per illustration at 24 fps; subtle zoom and pan.
 vf=f"scale=2100:1182,zoompan=z='min(zoom+0.00035,1.055)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=180:s=1920x1080:fps=24,format=yuv420p"
 subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-loop","1","-i",str(src),"-vf",vf,"-t","7.5","-r","24","-c:v","libx264","-preset","veryfast","-crf","20",str(dst)],check=True)
concat=OUT/"concat.txt"; concat.write_text("".join(f"file '{(CLIPS/f'{i:02d}.mp4').as_posix()}'\n" for i in range(len(scenes))))
silent=OUT/"picture.mp4"
subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(concat),"-c","copy",str(silent)],check=True)
audio=OUT/"narration.mp3"
if not audio.exists(): raise SystemExit("Fish Audio narration missing")
# Trim/pad picture to the actual voice duration; add a quiet original atmospheric bed.
duration=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",str(audio)],text=True))
if duration>64: raise SystemExit(f"Narration too long for 1-minute trailer: {duration:.2f}s")
target=60.0
music=OUT/"ambience.wav"
subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","lavfi","-i","anoisesrc=color=pink:amplitude=0.018:sample_rate=48000:duration=60","-af","lowpass=f=420,volume=0.35","-c:a","pcm_s16le",str(music)],check=True)
final=OUT/"prostokvashino-trailer-1min.mp4"
subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(silent),"-i",str(audio),"-i",str(music),"-filter_complex",f"[1:a]apad,atrim=0:{target},volume=1.0[voice];[2:a]volume=0.18[bed];[voice][bed]amix=inputs=2:duration=longest:dropout_transition=2,afade=t=out:st=57:d=3[a]","-map","0:v:0","-map","[a]","-t",str(target),"-c:v","copy","-c:a","aac","-b:a","192k","-movflags","+faststart",str(final)],check=True)
meta={"video":str(final),"duration_seconds":60,"narration_seconds":round(duration,2),"resolution":"1920x1080","fps":24,"visuals":"8 original vector-drawn illustrations; no AI video clips","voice":"Fish Audio"}
(OUT/"metadata.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2))
print(json.dumps(meta,ensure_ascii=False))
