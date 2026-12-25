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
urls=(
"https://pikaso.cdnpk.net/private/production/6461517663/render.png?token=exp=1798329600~hmac=a5a86c8a313f5b01415f1b8786947daf379071a9f4876994f7d95d965fccbbf3"
"https://pikaso.cdnpk.net/private/production/6461524360/render.png?token=exp=1798329600~hmac=9994d307ac8e09739014bf8f4963308cd4aa0ed20e53a72c71e18d8837cbf2c2"
"https://pikaso.cdnpk.net/private/production/6461524441/render.png?token=exp=1798329600~hmac=ed407742a7d5e6cbe0d571eb4e6d9a8af19891510d053733df8e21b117ab10be"
"https://pikaso.cdnpk.net/private/production/6461524523/render.png?token=exp=1798329600~hmac=2eecafed6169ad47fe9c342b71cd6c5c0decafefec6c7221fb24ba8786947daf"
"https://pikaso.cdnpk.net/private/production/6461524626/render.png?token=exp=1798329600~hmac=2db02a53a9d8447ca96fa8c25d8fca49c4d7baae140733cc9a37517f26e254"
"https://pikaso.cdnpk.net/private/production/6461524761/render.png?token=exp=1798329600~hmac=e0cbd58aa808ad99986c9d3ccf009eb1321667b1f49a65a74edc27cc39f90a5b"
"https://pikaso.cdnpk.net/private/production/6461524906/render.png?token=exp=1798329600~hmac=5e22c8fd8de3339f503c1f156bdf664b1c8275a2452de45de29dd0f257fa3066"
"https://pikaso.cdnpk.net/private/production/6461525014/render.png?token=exp=1798329600~hmac=34368b376c612913bd52fce28cbca5151b0b4bdfc0ca874510ee02f3ab9044c1"
"https://pikaso.cdnpk.net/private/production/6461525341/render.png?token=exp=1798329600~hmac=7b9144223872eeafae11209ac6cce088ee7c555e6a7ba6b27184a38352b7d07b"
"https://pikaso.cdnpk.net/private/production/6461525462/render.png?token=exp=1798329600~hmac=6c480dbb0e5075b8513ea6496bfe7ef0301db92bb085772657f65ae0544d2bfa"
"https://pikaso.cdnpk.net/private/production/6461525508/render.png?token=exp=1798329600~hmac=2d79f7bdf93775952d7dd491d375f3a2c3fbd95ec85521026f24a1ca9434cad9"
"https://pikaso.cdnpk.net/private/production/6461525583/render.png?token=exp=1798329600~hmac=d22e37125e46cbe4cddeafe1d34e651227b2e365e9845d471019cb183107827b"
"https://pikaso.cdnpk.net/private/production/6461537984/render.png?token=exp=1798329600~hmac=f16f9fd30f0ba6c04ff435abc2e141c18024ecfd7e06bb52baa4bc55e5d3051e"
"https://pikaso.cdnpk.net/private/production/6461538063/render.png?token=exp=1798329600~hmac=4fe452d6762dc497b6ebb5f08ea8a3d11f03a0605d1f26b48c70345021d5c7cc"
"https://pikaso.cdnpk.net/private/production/6461538091/render.png?token=exp=1798329600~hmac=1033d61c466d887010a53b2e4971bdb5fa4dba6b65b4bca1b24fc5f86c7122ed"
"https://pikaso.cdnpk.net/private/production/6461538320/render.png?token=exp=1798329600~hmac=d49387be45fa8af85a5790be7cb46cdb0e0679f1480021be75e49ae51377138f"
"https://pikaso.cdnpk.net/private/production/6461538346/render.png?token=exp=1798329600~hmac=7aff9cb26eec246ceac9051ffd3e826dc54b8faceb7244f4d6e942bddc5c27eb"
"https://pikaso.cdnpk.net/private/production/6461538589/render.png?token=exp=1798329600~hmac=b2b5e4042e5a199fb189630886be6a1c7ce588d9072e7b8f4dada70bbf9696e7"
"https://pikaso.cdnpk.net/private/production/6461538676/render.png?token=exp=1798329600~hmac=97479a83f442d681fcd8b13f77d4f1c1c7ab5b7630a962159104b811173fd0a8"
"https://pikaso.cdnpk.net/private/production/6461539075/render.png?token=exp=1798329600~hmac=1a77aa7268903e3ad440ab0749b86e04cc2981e73e6577e4453b1490e363a077"
)
names=(village empty_room staff forest post_office empty_chairs multiverse snow_maiden traveler energy blizzard memory footprints mailbox animal_friends boy_from_behind frozen_energy bicycle aurora empty_bowls)
for i in "${!urls[@]}"; do
  file="$ASSETS/${names[$i]}.png"
  cached="$SOURCE_ASSETS/${names[$i]}.png"
  if [[ -s "$cached" ]]; then
    cp "$cached" "$file"
  elif [[ ! -s "$file" ]]; then
    curl -fsSL --retry 3 "${urls[$i]}" -o "$file"
  fi
  test -s "$file"
done

# Two original AI-generated moving scenes (village anomaly / reality fracture).
AI1_URL="https://pikaso.cdnpk.net/private/production/6477111528/a03579d5-dca2-4102-ac60-4f8ee557854b-0.mp4?token=exp=1798329600~hmac=c0407010fd56f4f3602956140cd0c06120dad7e33be1762b8bbe4d03b6ba6ca6"
AI2_URL="https://pikaso.cdnpk.net/private/production/6477135176/cf2d1955-c083-4345-80a6-de0ecb754ab7-0.mp4?token=exp=1798329600~hmac=6cfac1c9a95e5609cee3286b0dbce948b5f5a6d7933944214dcf13544ee2dacf"
INTRO_URL="https://pikaso.cdnpk.net/private/production/6461474356/a3868d1c-d544-47b7-a997-7caa70d6fd18-0.mp4?token=exp=1798329600~hmac=efac61fb86ae5ae0bf2a29867a1d99ce33b6abd1b0d37a0ea2ebbde3950866089"
for spec in "ai-anomaly:$AI1_URL" "ai-fracture:$AI2_URL" "intro:$INTRO_URL"; do
  name="${spec%%:*}"; url="${spec#*:}"
  cached="$SOURCE_ASSETS/$name.mp4"
  if [[ -s "$cached" ]]; then cp "$cached" "$OUT/$name.mp4"; else curl -fsSL --retry 3 "$url" -o "$OUT/$name.mp4"; fi
  test -s "$OUT/$name.mp4"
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
  "$OUT/prostokvashino-documentary-complete.mp4" > "$OUT/film-metadata.json"
ffmpeg -hide_banner -v error -i "$OUT/prostokvashino-documentary-complete.mp4" -f null -
ffmpeg -hide_banner -i "$OUT/prostokvashino-documentary-complete.mp4" -af ebur128=framelog=quiet -f null - 2> "$OUT/audio-loudness.txt"
ffmpeg -hide_banner -i "$OUT/prostokvashino-documentary-complete.mp4" -af volumedetect -f null - 2> "$OUT/audio-levels.txt"
for point in 00:00:30 00:07:00 00:14:00 00:21:00 00:27:00; do
  safe="$(printf '%s' "$point" | tr ':' '-')"
  ffmpeg -hide_banner -loglevel error -y -ss "$point" -i "$OUT/prostokvashino-documentary-complete.mp4" -frames:v 1 "$OUT/check-$safe.jpg"
done
cat "$OUT/film-metadata.json"
cat "$OUT/audio-loudness.txt"
