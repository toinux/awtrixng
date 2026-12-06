#!/usr/bin/env bash
# Run apps in the headless AWTRIX NG simulator (awtrix-linux) and fail on any runtime error.
#
# Usage: tools/sim.sh [--size WxH]... [--secs N] [--capture-dir DIR] <app>...
#   --size         panel size, repeatable (default: 32x8 and 52x16, i.e. TC001 and TC002)
#   --secs         seconds each app stays selected per size (default: 30)
#   --capture-dir  save a PNG every 3 s as DIR/<app>-<size>-<n>.png
#
# The first run clones and builds awtrix-linux $AWTRIX_SIM_VERSION into $AWTRIX_SIM_CACHE.
# The simulator runs the device engine, Berry VM and instruction limit, but on the host CPU:
# it catches compile, runtime and instruction-limit errors, not the device frame rate.

set -euo pipefail

VERSION=${AWTRIX_SIM_VERSION:-v1.3.0}
CACHE=${AWTRIX_SIM_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/awtrix-ng-sim}
CLI=${AWTRIX_CLI:-awtrix-cli}
SRC="$CACHE/src-$VERSION"
BIN="$SRC/.pio/linux/awtrix-linux"

usage() {
  sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//' >&2
  exit 2
}

SIZES=()
SECS=30
CAPTURE_DIR=
APPS=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    --size) SIZES+=("${2:?--size needs WxH}"); shift 2 ;;
    --secs) SECS=${2:?--secs needs a number}; shift 2 ;;
    --capture-dir) CAPTURE_DIR=${2:?--capture-dir needs a path}; shift 2 ;;
    -h|--help) usage ;;
    -*) printf 'Unknown option: %s\n' "$1" >&2; usage ;;
    *) APPS+=("$1"); shift ;;
  esac
done
[ "${#APPS[@]}" -gt 0 ] || usage
[ "${#SIZES[@]}" -gt 0 ] || SIZES=(32x8 52x16)
[ -z "$CAPTURE_DIR" ] || mkdir -p "$CAPTURE_DIR"

build() {
  [ -x "$BIN" ] && return
  printf 'Building awtrix-linux %s in %s (first run only)...\n' "$VERSION" "$SRC" >&2
  mkdir -p "$CACHE"
  [ -d "$SRC/.git" ] || git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$VERSION" \
    https://github.com/Blueforcer/awtrix-ng.git "$SRC"
  (
    cd "$SRC"
    python3 -m venv .pio/venv-linux
    . .pio/venv-linux/bin/activate
    python -m pip install --quiet --disable-pip-version-check platformio
    pio pkg install -e native >/dev/null
    # Upstream builds with -Werror; OpenSSL 4 deprecates calls it still uses.
    cmake -S . -B .pio/linux -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_C_FLAGS=-Wno-deprecated-declarations \
      -DCMAKE_CXX_FLAGS=-Wno-deprecated-declarations >/dev/null
    cmake --build .pio/linux --parallel "$(nproc)" --target awtrix-linux >/dev/null
  )
}

SIM_PID=
DATA=
stop_sim() {
  if [ -n "$SIM_PID" ]; then
    kill "$SIM_PID" 2>/dev/null || true
    wait "$SIM_PID" 2>/dev/null || true
    SIM_PID=
  fi
  if [ -n "$DATA" ]; then
    rm -rf "$DATA"
    DATA=
  fi
}
trap stop_sim EXIT

start_sim() {  # $1 = WxH; sets TARGET
  local w=${1%x*} h=${1#*x} port
  port=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
  DATA=$(mktemp -d)
  "$BIN" --data "$DATA/data" --port "$port" --width "$w" --height "$h" \
    --webui "$SRC/webui/index.html" >"$DATA/sim.log" 2>&1 &
  SIM_PID=$!
  TARGET="http://127.0.0.1:$port"
  for _ in $(seq 1 50); do
    curl -sf -o /dev/null "$TARGET/api/v1/device" && return
    sleep 0.2
  done
  printf 'Simulator did not start at %s:\n' "$TARGET" >&2
  cat "$DATA/sim.log" >&2
  exit 1
}

script_error() {  # $1 = app name; prints the error, empty when healthy
  "$CLI" --target "$TARGET" --json script state | python3 -c '
import json, sys
name = sys.argv[1]
for s in json.load(sys.stdin)["scripts"]:
    if s["name"] == name:
        print(s["error_message"] or "")
        break
else:
    print("script not installed")
' "$1"
}

build
failed=0
for SIZE in "${SIZES[@]}"; do
  start_sim "$SIZE"
  for APP in "${APPS[@]}"; do
    SOURCE="apps/$APP/src/$APP.ax"
    [ -f "$SOURCE" ] || { printf 'Missing source: %s\n' "$SOURCE" >&2; exit 2; }
    NAME=$(awk '$1 == "#" && $2 == "@name" { print $3; exit }' "$SOURCE")

    if ! "$CLI" --target "$TARGET" --json script deploy "$NAME" --file "$SOURCE" \
        --minify --create --verify-secs 2 >"$DATA/deploy.json" 2>&1; then
      printf 'FAIL %s %s: deploy\n' "$APP" "$SIZE"
      cat "$DATA/deploy.json"
      failed=1
      continue
    fi

    # draw() only runs while the app is on screen: keep it selected against the rotation.
    end=$((SECONDS + SECS))
    n=0
    err=
    while [ "$SECONDS" -lt "$end" ]; do
      "$CLI" --target "$TARGET" --json apps select "$NAME" --fast >/dev/null
      sleep 3
      n=$((n + 1))
      [ -z "$CAPTURE_DIR" ] || "$CLI" --target "$TARGET" --json screen capture --format png \
        --output "$CAPTURE_DIR/$APP-$SIZE-$(printf %02d "$n").png" >/dev/null
      err=$(script_error "$NAME")
      [ -z "$err" ] || break
    done

    if [ -n "$err" ]; then
      printf 'FAIL %s %s: %s\n' "$APP" "$SIZE" "$err"
      failed=1
    else
      printf 'ok   %s %s (%ss)\n' "$APP" "$SIZE" "$SECS"
    fi
  done
  stop_sim
done
exit "$failed"
