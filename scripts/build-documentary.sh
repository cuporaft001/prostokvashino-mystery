#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
AUDIO="build/audio/narration-ru.mp3"
OUT="build/film"
ASSETS="$OUT/stills"
mkdir -p "$ASSETS" "$OUT/clips"
test -s "$AUDIO"

# Download the original 16:9 documentary stills generated for this film.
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
"https://pikaso.cdnpk.net/private/production/6461525583/render.png?token=exp=1798329600~hmac=d22e37125e46cbe4cddeafe1d34e651227b2e365e9845d471019cb183107827e"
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
chapters=("Простоквашино: аномальная территория" "Фёдор и потерянные друзья" "Волшебный посох" "Дорога между мирами" "Тайна Печкина" "Пустые места за столом" "Мультивселенная" "Снегурочка" "Путь Деда Мороза" "Энергия деревни" "Последняя метель" "Память" "Следы в снегу" "Почтальон и прошлое" "Матроскин и Шарик" "Мальчик у границы мира" "Энергия подо льдом" "Велосипед Печкина" "Окно между мирами" "Память о друзьях")
for i in "${!urls[@]}"; do
  file="$ASSETS/${names[$i]}.png"
  if [[ ! -s "$file" ]]; then curl -fL --retry 4 --retry-delay 2 "${urls[$i]}" -o "$file"; fi
  test -s "$file"
done

# The existing 10-second generated cinematic intro is used as the opening shot.
INTRO="$OUT/intro.mp4"
curl -fL --retry 4 --retry-delay 2 "https://pikaso.cdnpk.net/private/production/6461474356/a3868d1c-d544-47b7-a997-7caa70d6fd18-0.mp4?token=exp=1798329600~hmac=efac61fb86ae5e0bf2a29867a1d99ce33b6abd1b0d37a0ea2ebbde3950866089" -o "$INTRO"
ffmpeg -y -i "$INTRO" -an -vf "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text='ТАЙНА ПРОСТОКВАШИНО':fontcolor=white:fontsize=54:x=(w-text_w)/2:y=h*0.78:shadowcolor=black:shadowx=2:shadowy=2" -t 10 -r 24 -c:v libx264 -preset veryfast -crf 22 -pix_fmt yuv420p "$OUT/intro-title.mp4"

audio_seconds="$(ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "$AUDIO")"
target_seconds="$(python3 -c "print(max(60.0, float('$audio_seconds') - 10.0))")"
segment_seconds="$(python3 -c "print(float('$target_seconds') / 20.0)")"
font="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

for i in "${!names[@]}"; do
  file="$ASSETS/${names[$i]}.png"
  clip="$OUT/clips/clip-$(printf '%02d' "$i").mp4"
  label="${chapters[$i]//:/\\:}"
  # A slow, varied Ken Burns move keeps the stills cinematic rather than static.
  if (( i % 2 == 0 )); then
    motion="zoompan=z='min(zoom+0.000035,1.10)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1280x720:fps=24"
  else
    motion="zoompan=z='min(zoom+0.000035,1.10)':x='iw/2-(iw/zoom/2)+sin(on/850)*24':y='ih/2-(ih/zoom/2)+cos(on/900)*12':d=1:s=1280x720:fps=24"
  fi
  ffmpeg -y -loop 1 -framerate 24 -i "$file" -t "$segment_seconds" \
    -vf "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,$motion,eq=contrast=1.04:saturation=0.92,drawtext=fontfile=$font:text='$label':fontcolor=white:fontsize=28:x=70:y=h-86:box=1:boxcolor=black@0.42:boxborderw=14:enable='between(t,0,8)',format=yuv420p" \
    -an -r 24 -c:v libx264 -preset veryfast -crf 24 -pix_fmt yuv420p "$clip"
done

printf "file '%s'\n" "$OUT/intro-title.mp4" > "$OUT/visuals.txt"
for clip in "$OUT"/clips/clip-*.mp4; do printf "file '%s'\n" "$clip" >> "$OUT/visuals.txt"; done
ffmpeg -y -f concat -safe 0 -i "$OUT/visuals.txt" -c copy "$OUT/visuals.mp4"
ffmpeg -y -i "$OUT/visuals.mp4" -i "$AUDIO" -map 0:v:0 -map 1:a:0 -c:v copy -c:a aac -b:a 192k -ar 44100 -shortest -movflags +faststart "$OUT/prostokvashino-documentary-30min.mp4"

ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,r_frame_rate,sample_rate,channels -of json "$OUT/prostokvashino-documentary-30min.mp4" > "$OUT/film-metadata.json"
ffmpeg -v error -i "$OUT/prostokvashino-documentary-30min.mp4" -f null -
cat "$OUT/film-metadata.json"
