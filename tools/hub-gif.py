#!/usr/bin/env python3
"""Record an app in the headless simulator as LED-grid GIFs for AWTRIX Hub.

Usage: tools/hub-gif.py [--sizes 52x16,32x8] [--variants FILE] [--only 01,09] [--out DIR]
                        [--config JSON] [--time HH:MM] [--secs N] [--warmup N] <app>

Each pixel becomes a 14 px LED on a 2 px black grid (16 px per pixel, 832x256 for 52x16);
unlit LEDs stay dim grey so the grid shows on black.

--variants: JSON list of {"name", "config", "time"?}; one GIF per variant and size, written to
  DIR/<size>/<app>-<name>.gif. Without it, one GIF per size from --config and --time.
--time HH:MM: the panel shows HH:MM, then the next minute ~2 s into the recording. The simulator
  clock is shifted with a whole-minute POSIX TZ offset, so apps that animate on the minute
  (epoch_ms % 60000) animate on camera. The recording then waits for the next UTC minute.
--secs: recorded length (default 6; the Hub rejects GIFs over 10 s).
--warmup: seconds to settle before recording when no --time is set (default 4).

All sims of one size run in parallel. Needs the simulator built by tools/sim.sh, awtrix-cli
and ffmpeg.
"""
import argparse, json, os, shutil, socket, subprocess, sys, tempfile, threading, time, urllib.request

VERSION = os.environ.get("AWTRIX_SIM_VERSION", "v1.3.0")
CACHE = os.environ.get("AWTRIX_SIM_CACHE") or os.path.join(
    os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "awtrix-ng-sim")
SRC = f"{CACHE}/src-{VERSION}"
BIN = f"{SRC}/.pio/linux/awtrix-linux"
CLI = os.environ.get("AWTRIX_CLI", "awtrix-cli")
FPS, BEFORE = 20, 2.0
CELL, GAP, OFF = 16, 2, 22


def http(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3) as r:
        return r.read()


def tz_for(hhmm, boundary):
    """POSIX TZ under which the UTC minute `boundary` reads as hhmm + 1 minute."""
    h, m = map(int, hhmm.split(":"))
    off = (h * 60 + m + 1 - (boundary // 60) % 1440) % 1440
    if off >= 720:
        off -= 1440
    a = abs(off)
    return f"HUB{'-' if off >= 0 else '+'}{a // 60}:{a % 60:02d}"  # POSIX writes UTC+X as -X


def led(c):
    # Lit colours add on top of the unlit grey, so dim pixels never look darker than an off LED.
    return bytes(OFF + v * (255 - OFF) // 255 for v in ((c >> 16) & 255, (c >> 8) & 255, c & 255))


def write_gif(frames, out):
    work = tempfile.mkdtemp()
    try:
        black = bytes(3 * GAP)
        for i, f in enumerate(frames):
            w, h = f["width"], f["height"]
            img = bytearray()
            for y in range(h):
                row = b"".join(led(c) * (CELL - GAP) + black for c in f["pixels"][y * w:(y + 1) * w])
                img += row * (CELL - GAP) + bytes(3 * w * CELL) * GAP
            with open(f"{work}/f{i:04d}.ppm", "wb") as o:
                o.write(f"P6 {w * CELL} {h * CELL} 255\n".encode() + img)
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(FPS), "-i", f"{work}/f%04d.ppm",
                        "-vf", "split[a][b];[a]palettegen=max_colors=256:stats_mode=full[p];[b][p]paletteuse=dither=none",
                        "-loop", "0", out], check=True)
    finally:
        shutil.rmtree(work)


class Sim:
    def __init__(self, size, source, app_name, variant):
        self.size, self.source, self.app_name, self.variant = size, source, app_name, variant
        self.work = tempfile.mkdtemp()
        s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
        self.url = f"http://127.0.0.1:{port}"
        w, h = size.split("x")
        self.proc = subprocess.Popen([BIN, "--data", f"{self.work}/data", "--port", str(port), "--width", w, "--height", h,
                                      "--webui", f"{SRC}/webui/index.html"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.frames, self.err = [], None

    def cli(self, *args):
        return subprocess.run([CLI, "--target", self.url, "--json", *args], check=True, capture_output=True, text=True).stdout

    def setup(self, boundary):
        try:
            for _ in range(50):
                try:
                    http("GET", self.url + "/api/v1/device"); break
                except OSError:
                    time.sleep(0.2)
            if self.variant.get("time"):
                http("PUT", self.url + "/api/v1/system", {"tz": tz_for(self.variant["time"], boundary)})
            self.cli("script", "deploy", self.app_name, "--file", self.source, "--minify", "--create", "--verify-secs", "2")
            if self.variant.get("config"):
                self.cli("script", "config-put", self.app_name, "--values", json.dumps(self.variant["config"]))
            # Keep the rotation from cutting into the recording.
            http("PATCH", self.url + "/api/v1/settings", {"autoTransition": False, "appDurationMs": 600000})
            self.cli("apps", "select", self.app_name, "--fast")
        except Exception as e:
            self.err = f"setup: {getattr(e, 'stderr', '') or e}"

    def record(self, start, count):
        for i in range(count):
            delay = start + i / FPS - time.time()
            if delay > 0:
                time.sleep(delay)
            try:
                self.frames.append(json.loads(http("GET", self.url + "/api/v1/display/screen")))
            except OSError as e:
                self.err = f"capture: {e}"; return
        if f'"current_app":"{self.app_name}"' not in self.cli("apps", "active-get").replace(" ", ""):
            self.err = "another app took the screen during recording"

    def close(self):
        self.proc.terminate()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        shutil.rmtree(self.work, ignore_errors=True)


def parallel(fn, sims, *args):
    threads = [threading.Thread(target=getattr(s, fn), args=args) for s in sims]
    for t in threads: t.start()
    for t in threads: t.join()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("app")
    p.add_argument("--sizes", default="52x16")
    p.add_argument("--variants")
    p.add_argument("--only")
    p.add_argument("--out", default=".")
    p.add_argument("--config")
    p.add_argument("--time")
    p.add_argument("--secs", type=float, default=6)
    p.add_argument("--warmup", type=float, default=4)
    a = p.parse_args()

    if not os.access(BIN, os.X_OK):
        sys.exit(f"Simulator missing: run tools/sim.sh {a.app} once to build it.")
    source = f"apps/{a.app}/src/{a.app}.ax"
    app_name = next(l.split()[2] for l in open(source) if l.startswith("# @name"))
    if a.variants:
        variants = json.load(open(a.variants))
        if a.only:
            variants = [v for v in variants if v["name"].split("-")[0] in a.only.split(",")]
    else:
        variants = [{"name": "", "config": json.loads(a.config) if a.config else {}, "time": a.time}]
    timed = any(v.get("time") for v in variants)

    failed = False
    for size in a.sizes.split(","):
        boundary = (int(time.time()) // 60 + 1) * 60
        if boundary - time.time() < 25:  # leave time for deploy and verify
            boundary += 60
        sims = [Sim(size, source, app_name, v) for v in variants]
        try:
            parallel("setup", sims, boundary)
            ok = [s for s in sims if not s.err]
            start = boundary - BEFORE if timed else time.time() + a.warmup
            parallel("record", ok, start, int(a.secs * FPS))
            for s in sims:
                name = f"{a.app}-{s.variant['name']}" if s.variant["name"] else f"{a.app}-{size}"
                out = os.path.join(a.out, size, name + ".gif") if a.variants else os.path.join(a.out, name + ".gif")
                if s.err:
                    failed = True
                    print(f"{size} {s.variant['name']}: ERROR {s.err}", file=sys.stderr)
                    continue
                write_gif(s.frames, out)
                print(f"{out}: {len(s.frames)} frames, {os.path.getsize(out) // 1024} KB")
        finally:
            for s in sims:
                s.close()
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
