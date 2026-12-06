# Berry performance on AWTRIX

Measured numbers for render-heavy apps (per-pixel loops, fractals, fields). Decide the render
strategy from these before promising a frame rate.

## Budgets

| Limit | Value | Consequence |
|---|---|---|
| Frame | `draw()` ~40×/s, 25 ms target | overruns slow the whole panel, nothing errors |
| VM instructions per call | 200 000 on ESP32 **and** the headless simulator; 2 000 000 on TC002 | `runtime_error: instruction limit exceeded`, the app stops |
| Cost on ESP32 (TC001) | list read ~25 µs, local arithmetic ~5 µs per operation | 256 px × a few dozen ops already fills a frame |
| Float | `real` is float32, ε = 1.19e-7 | coordinate detail ends near 1e-5 relative; Mandelbrot zoom tops out at ~×12 500 |
| Install heap | ~11 KB (LavaLamp) to ~25 KB (Mandelbrot) on a 96 KB shared heap | logged as `vm heap +N bytes` at install |

## Patterns that held

- **Bound work two ways.** A time budget (`now_ms()` deadline) protects a slow CPU; a work counter
  protects the instruction limit on a fast one. A time-only budget passed on the ESP32 and failed
  in the simulator: 18 ms on a desktop CPU is far more than 200 000 instructions.
- **Progressive render + cheap display.** When a full image costs more than a frame (Mandelbrot:
  1–8 images/s on ESP32), render across frames into a back buffer and display the last finished
  image every frame, transformed cheaply (magnified toward the zoom centre).
- **Hot loops touch locals only.** Copy members and lists to locals before the loop; unroll small
  fixed sets into locals (LavaLamp's six blob slots).
- **`bytes` for per-pixel buffers**: one byte per entry, indexable like a list.
- **Fixed point with headroom.** Keep products under 2³¹; scale divisors up (`4194304 / r²`, then
  `>> 16`) so larger panels keep precision.

## Panel size

Code reads `width()`/`height()`, and sizes tuned on 8 rows scale by `height() / 8`. Run
`tools/sim.sh` at `32x8` and `52x16` before calling an app panel-independent.
