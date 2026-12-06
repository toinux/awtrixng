#!/usr/bin/env bash
# Record an app in the headless simulator as a native-size animated GIF for AWTRIX Hub.
#
# Usage: tools/hub-gif.sh [--size WxH] [--secs N] [--warmup N] [--out FILE] <app>
#   --size    panel size (default: 52x16)
#   --secs    recorded length; AWTRIX Hub rejects GIFs over 10 s (default: 9)
#   --warmup  seconds to let the animation settle before recording (default: 4)
#   --out     output GIF (default: <app>-<size>.gif in the current directory)
#   --config  JSON object of @config values to apply before recording, e.g. '{"pal":"ember"}'
#
# Needs the simulator built by tools/sim.sh, awtrix-cli and ffmpeg. Frames are grabbed at ~10 fps;
# the GIF stays at panel resolution because the Hub draws native-size covers in an LED mockup.

set -euo pipefail

VERSION=${AWTRIX_SIM_VERSION:-v1.3.0}
CACHE=${AWTRIX_SIM_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/awtrix-ng-sim}
CLI=${AWTRIX_CLI:-awtrix-cli}
SRC="$CACHE/src-$VERSION"
BIN="$SRC/.pio/linux/awtrix-linux"

usage() {
  sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//' >&2
  exit 2
}

SIZE=52x16
SECS=9
WARMUP=4
OUT=
CONFIG=
APP=
while [ "$#" -gt 0 ]; do
  case "$1" in
    --size) SIZE=${2:?--size needs WxH}; shift 2 ;;
    --secs) SECS=${2:?--secs needs a number}; shift 2 ;;
    --warmup) WARMUP=${2:?--warmup needs a number}; shift 2 ;;
    --out) OUT=${2:?--out needs a path}; shift 2 ;;
    --config) CONFIG=${2:?--config needs a JSON object}; shift 2 ;;
    -h|--help) usage ;;
    -*) printf 'Unknown option: %s\n' "$1" >&2; usage ;;
    *) APP=$1; shift ;;
  esac
done
[ -n "$APP" ] || usage
[ -x "$BIN" ] || { printf 'Simulator missing: run tools/sim.sh %s once to build it.\n' "$APP" >&2; exit 1; }
SOURCE="apps/$APP/src/$APP.ax"
[ -f "$SOURCE" ] || { printf 'Missing source: %s\n' "$SOURCE" >&2; exit 2; }
NAME=$(awk '$1 == "#" && $2 == "@name" { print $3; exit }' "$SOURCE")
OUT=${OUT:-$APP-$SIZE.gif}

WORK=$(mktemp -d)
SIM_PID=
cleanup() {
  [ -z "$SIM_PID" ] || { kill "$SIM_PID" 2>/dev/null || true; wait "$SIM_PID" 2>/dev/null || true; }
  rm -rf "$WORK"
}
trap cleanup EXIT

port=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
"$BIN" --data "$WORK/data" --port "$port" --width "${SIZE%x*}" --height "${SIZE#*x}" \
  --webui "$SRC/webui/index.html" >"$WORK/sim.log" 2>&1 &
SIM_PID=$!
TARGET="http://127.0.0.1:$port"
for _ in $(seq 1 50); do curl -sf -o /dev/null "$TARGET/api/v1/device" && break; sleep 0.2; done

"$CLI" --target "$TARGET" --json script deploy "$NAME" --file "$SOURCE" --minify --create \
  --verify-secs 2 >/dev/null
[ -z "$CONFIG" ] || "$CLI" --target "$TARGET" --json script config-put "$NAME" --values "$CONFIG" >/dev/null
# awtrix-cli settings patch does not know autoTransition: patch the API directly so the
# rotation never cuts into the recording.
curl -sf -X PATCH -H 'Content-Type: application/json' \
  -d '{"autoTransition":false,"appDurationMs":600000}' "$TARGET/api/v1/settings" >/dev/null
"$CLI" --target "$TARGET" --json apps select "$NAME" --fast >/dev/null
sleep "$WARMUP"

mkdir "$WORK/frames"
frames=$((SECS * 10))
start=$(date +%s%N)
for n in $(seq -w 1 "$frames"); do
  "$CLI" --target "$TARGET" --json screen capture --format png --output "$WORK/frames/f$n.png" >/dev/null
  sleep 0.085
done
elapsed_ms=$((($(date +%s%N) - start) / 1000000))

current=$("$CLI" --target "$TARGET" --json apps active-get)
case "$current" in
  *"\"current_app\":\"$NAME\""*) ;;
  *) printf 'Another app took the screen during recording: %s\n' "$current" >&2; exit 1 ;;
esac

# Play back at the real capture rate so the motion keeps its speed.
fps=$(python3 -c "print(round($frames * 1000 / $elapsed_ms, 2))")
ffmpeg -loglevel error -y -framerate "$fps" -pattern_type glob -i "$WORK/frames/*.png" \
  -vf "split[a][b];[a]palettegen=max_colors=256:stats_mode=full[p];[b][p]paletteuse=dither=none" \
  -loop 0 "$OUT"
printf '%s: %s frames, %s fps, %s s\n' "$OUT" "$frames" "$fps" "$(python3 -c "print(round($frames / $fps, 1))")"
