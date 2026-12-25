#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
OUT="build/film"
SOURCE_ASSETS="production/assets/documentary-source"
ASSETS="$OUT/stills"
CARDS="$OUT/cards"
CLIPS="$OUT/clips"
AUDIO="build/audio/narration-ru.mp3"
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
mkdir -p "$ASSETS" "$CARDS" "$CLIPS" build/audio

# Restore the verified feature-length narration from the successful Actions artifact.
ARTIFACT_ID="17609385371"
ZIP="$OUT/narration-long.zip"
curl -fsSL --retry 3 -H "Authorization: Bearer ${GITHUB_TOKEN:?GITHUB_TOKEN is required}" \
  -H "Accept: application/vnd.github+json" \
  "https://api.github.com/repos/${GITHUB_REPOSITORY}/actions/artifacts/${ARTIFACT_ID}/zip" -o "$ZIP"
unzip -p "$ZIP" narration-ru.mp3 > "$AUDIO"
test -s "$AUDIO"
audio_seconds="$(ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "$AUDIO")"

# Original 16:9 documentary reconstruction stills prepared for this project.
names=(village empty_room staff forest post_office empty_chairs multiverse snow_maiden traveler energy blizzard memory footprints mailbox animal_friends boy_from_behind frozen_energy bicycle aurora empty_bowls)
for name in "${names[@]}"; do
  file="$ASSETS/$name.png"
  cached="$SOURCE_ASSETS/$name.png"
  test -s "$cached" || { echo "Missing cached documentary asset: $cached"; exit 1; }
  cp "$cached" "$file"
done

# The three source videos are cached locally; no expiring Pikaso URLs remain.
for name in ai-anomaly ai-fracture intro; do
  cached="$SOURCE_ASSETS/$name.mp4"
  test -s "$cached" || { echo "Missing cached documentary video: $cached"; exit 1; }
  cp "$cached" "$OUT/$name.mp4"
done

# Ten designed dossier cards: graphic inserts, not fabricated archival material.
make_card() {
  local id="$1" title="$2" subtitle="$3" number="$4"
  local tf="$CARDS/${id}-title.txt" sf="$CARDS/${id}-subtitle.txt" nf="$CARDS/${id}-number.txt"
  printf '%s' "$title" > "$tf"; printf '%s' "$subtitle" > "$sf"; printf '%s' "$number" > "$nf"
  ffmpeg -hide_banner -loglevel error -y -f lavfi -i "color=c=0x081521:s=1280x720" -frames:v 1 \
    -vf "drawbox=x=72:y=74:w=1136:h=570:color=0x80d7e7@0.24:t=2,drawbox=x=72:y=74:w=9:h=570:color=0xc9a66b:t=fill,drawbox=x=112:y=188:w=1050:h=2:color=0x80d7e7@0.55:t=fill,drawtext=fontfile=$FONT:textfile=$nf:fontcolor=0xc9a66b:fontsize=22:x=116:y=126,drawtext=fontfile=$FONT:textfile=$tf:fontcolor=white:fontsize=48:x=116:y=250:shadowcolor=black@0.8:shadowx=2:shadowy=2,drawtext=fontfile=$FONT:textfile=$sf:fontcolor=0xc8d5df:fontsize=25:x=116:y=340:shadowcolor=black@0.8:shadowx=1:shadowy=1,drawtext=fontfile=$FONT:text='ДОКУМЕНТАЛЬНОЕ РАССЛЕДОВАНИЕ':fontcolor=0x8da3b3:fontsize=17:x=116:y=580" \
    "$CARDS/$id.png"
}
make_card map "АНОМАЛЬНАЯ ЗОНА" "События, которые повторяются слишком часто" "ДОСЬЕ 01"
make_card memory "ДВА ПУСТЫХ МЕСТА" "Память о Матроскине и Шарике" "ДОСЬЕ 02"
make_card fracture "РАЗЛОМ РЕАЛЬНОСТИ" "Эксперимент, открывший другие миры" "ДОСЬЕ 03"
make_card multiverse "ОДИН МАЛЬЧИК — МНОГО СУДЕБ" "Ветви одной истории расходятся" "ДОСЬЕ 04"
make_card pechkin "ПЕЧКИН / КУРОЧКИН?" "Две личности. Одно возможное прошлое." "ДОСЬЕ 05"
make_card staff "ПОСОХ КАК КОНТЕЙНЕР" "Энергия деревни получает новую форму" "ДОСЬЕ 06"
make_card loss "СИЛА СОХРАНЕНА. СВЯЗЬ ПОТЕРЯНА." "Цена, которую Фёдор не предвидел" "ДОСЬЕ 07"
make_card snowmaiden "СНЕГУРОЧКА" "Ответ энергии на одиночество" "ДОСЬЕ 08"
make_card loop "ВРЕМЕННАЯ ПЕТЛЯ" "Мальчик возвращается к тем, кем мог стать" "ДОСЬЕ 09"
make_card ending "ПОСЛЕДНЕЕ ЖЕЛАНИЕ" "Вернуть тех, кого уже нельзя вернуть" "ДОСЬЕ 10"

# Opening shot and the two moving AI sequences.
ffmpeg -hide_banner -loglevel error -y -i "$OUT/intro.mp4" -an -vf "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=24,setsar=1,drawtext=fontfile=$FONT:text='ТАЙНА ПРОСТОКВАШИНО':fontcolor=white:fontsize=52:x=(w-text_w)/2:y=h*0.80:shadowcolor=black:shadowx=2:shadowy=2,format=yuv420p" -frames:v 240 -r 24 -c:v libx264 -preset veryfast -crf 23 "$CLIPS/000-intro.mp4"
ffmpeg -hide_banner -loglevel error -y -i "$OUT/ai-anomaly.mp4" -an -vf "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=24,setsar=1,format=yuv420p" -frames:v 120 -r 24 -c:v libx264 -preset veryfast -crf 23 "$CLIPS/001-ai-anomaly.mp4"
ffmpeg -hide_banner -loglevel error -y -i "$OUT/ai-fracture.mp4" -an -vf "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=24,setsar=1,format=yuv420p" -frames:v 120 -r 24 -c:v libx264 -preset veryfast -crf 23 "$CLIPS/002-ai-fracture.mp4"

# 128 editorial beats using the 20 base artworks and 10 original motion-graphic cards.
chapter_titles=("ПРОСТОКВАШИНО: АНОМАЛЬНАЯ ЗОНА" "ПОТЕРЯ ДРУЗЕЙ И ОТКРЫТИЕ МУЛЬТИВСЕЛЕННОЙ" "ТАЙНА ПЕЧКИНА" "ДЕД МОРОЗ И ЦЕНА ВОЛШЕБСТВА" "СНЕГУРОЧКА И ПОСЛЕДНЕЕ ЖЕЛАНИЕ")
captions=(
"Деревня, в которой совпадения повторяются" "Следы энергии уходят под снег" "Обычные дома — необычные правила" "Фёдор начинает замечать закономерности"
"Матроскин и Шарик становятся семьёй" "В одной линии друзья исчезают" "Дом остаётся, но прежняя жизнь разрушена" "Надежда превращается в эксперимент"
"Светящийся шар меняет границу мира" "За разломом обнаруживаются другие версии" "Один выбор — несколько судеб" "Мультивселенная становится дорогой"
"Печкин скрывает не только старые привычки" "След Курочкина ведёт к другой истории" "Энергия оценивает прошлое человека" "Фёдор даёт ему второй шанс"
"Посох удерживает силу Простоквашино" "Чудо начинает работать на расстоянии" "Следы друзей растворяются в метели" "Снегурочка рождается из синего света"
"Помощь другим становится смыслом пути" "Петля замыкается вокруг Фёдора" "Миллионы желаний — одно невозможное" "Последнее желание остаётся невыполненным"
)
transitions=(fade dissolve smoothleft wipeleft slideright fadeblack radial wipeup)
for i in $(seq 0 127); do
  clip_no=$((i + 3))
  file="$CLIPS/$(printf '%03d' "$clip_no").mp4"
  chapter=$((i / 26))
  caption_file="$OUT/caption-$i.txt"
  chapter_file="$OUT/chapter-$i.txt"
  case "$chapter" in
    0) caption_index=$((i % 4)) ;;
    1) caption_index=$((4 + (i - 26) % 4)) ;;
    2) caption_index=$((8 + (i - 52) % 4)) ;;
    3) caption_index=$((12 + (i - 78) % 4)) ;;
    *) caption_index=$((16 + (i - 104) % 8)) ;;
  esac
  printf '%s' "${captions[$caption_index]}" > "$caption_file"
  printf '%s' "ГЛАВА $((chapter + 1)) / ${chapter_titles[$chapter]}" > "$chapter_file"

  if (( i % 13 == 0 )); then
    card_index=$(((i / 13) % 10))
    card_names=(map memory fracture multiverse pechkin staff loss snowmaiden loop ending)
    source="$CARDS/${card_names[$card_index]}.png"
  else
    image_index=$(((i * 7 + chapter * 3 + i / 5) % 20))
    source="$ASSETS/${names[$image_index]}.png"
  fi

  case $((i % 6)) in
    0) motion="zoompan=z='min(zoom+0.00030,1.10)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1280x720:fps=24" ;;
    1) motion="zoompan=z='max(1.0,1.10-0.00030*on)':x='iw/2-(iw/zoom/2)+sin(on/45)*18':y='ih/2-(ih/zoom/2)':d=1:s=1280x720:fps=24" ;;
    2) motion="zoompan=z='1.08':x='(iw-iw/zoom)*on/314':y='ih/2-(ih/zoom/2)':d=1:s=1280x720:fps=24" ;;
    3) motion="zoompan=z='1.08':x='(iw-iw/zoom)*(1-on/314)':y='ih/2-(ih/zoom/2)':d=1:s=1280x720:fps=24" ;;
    4) motion="zoompan=z='min(zoom+0.00025,1.08)':x='(iw-iw/zoom)*0.25':y='(ih-ih/zoom)*0.18':d=1:s=1280x720:fps=24" ;;
    5) motion="zoompan=z='1.07':x='iw/2-(iw/zoom/2)+cos(on/50)*14':y='ih/2-(ih/zoom/2)+sin(on/55)*9':d=1:s=1280x720:fps=24" ;;
  esac

  frames=315
  if (( i < 16 )); then frames=316; fi
  ffmpeg -hide_banner -loglevel error -y -loop 1 -framerate 24 -i "$source" -frames:v "$frames" \
    -vf "scale=1600:900:force_original_aspect_ratio=increase,crop=1600:900,$motion,eq=contrast=1.04:saturation=0.94,drawbox=x=0:y=0:w=1280:h=102:color=black@0.24:t=fill,drawbox=x=0:y=552:w=1280:h=168:color=black@0.55:t=fill,drawbox=x=60:y=584:w=6:h=86:color=0xc9a66b@0.95:t=fill,drawtext=fontfile=$FONT:textfile=$chapter_file:fontcolor=0xd7e6ee:fontsize=17:x=60:y=42:shadowcolor=black@0.8:shadowx=1:shadowy=1,drawtext=fontfile=$FONT:textfile=$caption_file:fontcolor=white:fontsize=29:x=84:y=602:shadowcolor=black@0.8:shadowx=2:shadowy=2,drawtext=fontfile=$FONT:text='РЕКОНСТРУКЦИЯ':fontcolor=0xd7c29e:fontsize=14:x=w-210:y=h-42,format=yuv420p" \
    -an -r 24 -c:v libx264 -preset veryfast -crf 24 -pix_fmt yuv420p "$file"
done

# Assemble 131 shots with 130 varied transitions. All timings are frame-accurate.
clip_files=("$CLIPS/000-intro.mp4" "$CLIPS/001-ai-anomaly.mp4" "$CLIPS/002-ai-fracture.mp4")
for clip in "$CLIPS"/[0-9][0-9][0-9].mp4; do
  clip_files+=("$clip")
done
input_args=(); for clip in "${clip_files[@]}"; do input_args+=(-i "$clip"); done
filter=""
prev_frames=0
for i in $(seq 0 130); do
  if (( i == 0 )); then
    filter="[0:v]settb=AVTB,setpts=PTS-STARTPTS,fps=24,setsar=1,format=yuv420p[v0]"
    prev_frames=240
    continue
  fi
  filter+=";[$i:v]settb=AVTB,setpts=PTS-STARTPTS,fps=24,setsar=1,format=yuv420p[in$i]"
  if (( i == 1 || i == 2 )); then
    this_frames=120
  else
    still_index=$((i - 3)); this_frames=315
    if (( still_index < 16 )); then this_frames=316; fi
  fi
  offset_frames=$((prev_frames - i * 10))
  offset="$(awk -v f="$offset_frames" 'BEGIN { printf "%.6f", f/24 }')"
  transition="${transitions[$(((i - 1) % ${#transitions[@]}))]}"
  filter+=";[v$((i - 1))][in$i]xfade=transition=$transition:duration=0.416667:offset=$offset[v$i]"
  prev_frames=$((prev_frames + this_frames))
done
ffmpeg -hide_banner -loglevel error -y "${input_args[@]}" -filter_complex "$filter" -map "[v130]" -an -r 24 -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p -movflags +faststart "$OUT/visuals-crossfade.mp4"

# Narration master: preserve clarity, normalize dialogue and limit peaks below -1.5 dBFS.
# No unlicensed or unapproved music is added.
ffmpeg -hide_banner -loglevel error -y -i "$OUT/visuals-crossfade.mp4" -i "$AUDIO" \
  -map 0:v:0 -map 1:a:0 -filter:a "highpass=f=65,lowpass=f=15000,loudnorm=I=-16:TP=-1.5:LRA=11,alimiter=limit=0.90" \
  -t "$audio_seconds" -c:v copy -c:a aac -b:a 192k -ar 48000 -ac 2 -movflags +faststart \
  "$OUT/prostokvashino-documentary-30min.mp4"

ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,r_frame_rate,sample_rate,channels -of json \
  "$OUT/prostokvashino-documentary-30min.mp4" > "$OUT/film-metadata.json"
ffmpeg -hide_banner -v error -i "$OUT/prostokvashino-documentary-30min.mp4" -f null -
ffmpeg -hide_banner -i "$OUT/prostokvashino-documentary-30min.mp4" -af ebur128=framelog=quiet -f null - 2> "$OUT/audio-loudness.txt"
ffmpeg -hide_banner -i "$OUT/prostokvashino-documentary-30min.mp4" -af volumedetect -f null - 2> "$OUT/audio-levels.txt"
for point in 00:00:30 00:07:00 00:14:00 00:21:00 00:27:00; do
  safe="$(printf '%s' "$point" | tr ':' '-')"
  ffmpeg -hide_banner -loglevel error -y -ss "$point" -i "$OUT/prostokvashino-documentary-30min.mp4" -frames:v 1 "$OUT/check-$safe.jpg"
done
cat "$OUT/film-metadata.json"
cat "$OUT/audio-loudness.txt"
