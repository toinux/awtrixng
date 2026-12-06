# AGENTS.md

## Hard rule

- **Never `git commit` or `git push` without the user's explicit approval.** No exceptions, even for changes made at their request.

## What this repo is

- Independent AWTRIX NG apps live in `apps/<app>/`, each with an `awtrix.toml` and Berry source at `src/<app>.ax`.
- Root-level `<app>.ax` paths are compatibility symlinks for legacy callers. `deploy.sh` now reads the project source directly and delegates minification and upload to `awtrix-cli`.
- **Simulator:** `tools/sim.sh <app>...` compiles and runs apps in the headless AWTRIX NG engine (`awtrix-linux`) at 32×8 and 52×16 (`--size WxH` for others) and fails on any runtime error. Run it after every `.ax` change, before the device; it is the only way to test other panel sizes. It shares the ESP32 instruction limit but not its CPU speed: frame rate and heap still need the device.
- Each source has its own semver `# @version`. Releases are independent per app via `<app>-vX.Y.Z` tags (e.g., `anothertime-v1.4.0`). The workflow validates the tag against the source header and publishes that app's minified asset.
- When bumping a source version, update `# @version`, the README script table and relevant user-facing descriptions. Stable tags must match the source version; prerelease tags may add a suffix (for example, `tesla-v1.6.0-rc.1`).
- `project.version` is required manifest metadata; release versions come from the source `# @version` and tag.

## Commands

- **Validate a project (offline):**
  ```sh
  awtrix-cli --json project validate --manifest apps/anothertime/awtrix.toml
  awtrix-cli --json project validate --manifest apps/tesla/awtrix.toml
  ```
  - Project setup and installation guidance: `README.md#development`.

- **Minify a source:**
  ```sh
  awtrix-cli minify --force apps/anothertime/src/anothertime.ax
  ```
  - `awtrix-cli minify` writes `anothertime.min.ax` beside the source without changing it; without `--force` it fails with `OUTPUT_EXISTS` when that file already exists. `*.min.ax` are generated artifacts — never commit them (see `.gitignore`).

- **Deploy (local development):**
  ```sh
  ./deploy.sh anothertime
  ```
  - Reads `AWTRIX_IP` (and optional `AWTRIX_AUTH`) from `.env` (copy `.env.example` → `.env`).
  - Uses `awtrix-cli script deploy --minify` with the source under `apps/<app>/src/`. Deployment is create-only by default. Pass `--force` to replace an installed app; this is unconditional and does not protect concurrent remote changes.
  - **Obtain deployment permission before changing the physical device.** Existing permission covers deployments and mockups within the scope the user granted.

- **Release (automated):**
  - After explicit push approval, push a tag such as `anothertime-v1.4.0` or `tesla-v1.6.0-rc.1`.
  - GitHub Actions downloads checksum-verified awtrix-cli v0.3.1, minifies only the tagged app, verifies the source version, generates release notes since its previous app tag, and publishes a `<app>-<version>.ax` asset.
  - Review the pinned awtrix-cli version periodically and update it deliberately. Release publishing requires job-level `contents: write`.

- **Validate release automation without publishing:** push to a `feature/**` branch or open a pull request to `main`. `.github/workflows/release-validation.yml` validates every project and its stable/prerelease tag forms, minifies each script with the pinned CLI, and uploads downloadable `.ax` candidates for 7 days. It has read-only repository permission and does not create a GitHub Release. It does not run the simulator: `tools/sim.sh` is a local development check.

- **Verify an install:** a successful HTTP status alone does not establish Berry compilation. Select the app, then observe runtime state and capture the framebuffer with the CLI:
  ```sh
  APP_NAME=Anothertime # use Tesla for the Tesla app
  awtrix-cli --target "http://$AWTRIX_IP" --json apps select "$APP_NAME" --fast
  awtrix-cli --target "http://$AWTRIX_IP" --json script verify "$APP_NAME" --duration-secs 10 --capture "/tmp/opencode/$APP_NAME.png"
  ```
  - For authenticated devices, configure the CLI profile or set `AWTRIX_USERNAME` and `AWTRIX_PASSWORD`.
  - Check that `start_verified` is `true` and `runtime_error` is `null`. A saved app config overrides source-header defaults. Inspect the capture to confirm the intended display.
  - The rotation moves on after ~7 s: run `apps select` before each capture. `script verify` windows under 3 s can report `SCRIPT_NOT_RUNNING` for a healthy script.
  - For a capture series, `tools/capture-sheet.py -o sheet.png <png>...` builds one enlarged sheet and prints lit/black/peak per frame.

## Refactoring safely

- Before a rename/restructure, minify a baseline with `awtrix-cli`, edit, minify again and compare.
- Run `awtrix-cli minify --force` after every `.ax` edit. Successful minification does **not** establish valid Berry syntax; `tools/sim.sh` establishes compilation and runtime health, the device then confirms frame rate, heap and the framebuffer.

## Minifier constraints

- The minifier only rewrites class-field references written literally as `self.field`; alias access such as `widget.field` is not renamed and can break output. Check alias-style field access before refactoring fields.
- Class methods are not renamed. Keep method definitions and call sites synchronized; `init`, `loop` and `draw` are firmware entry points and must retain their names.
- Avoid local names that shadow AWTRIX globals.
- Keep `# @` metadata in the leading header block so the device and minifier can read it.

## Script conventions (AWTRIX-specific)

- Before editing a `.ax` file, follow `.agents/skills/awtrix-berry-app/SKILL.md` and load only the references it points to for the task. That skill is the source of truth for the Berry API; use the `awtrix-cli` skill for supported device operations. If the local skill is missing, see [`README.md#agent-setup`](README.md#agent-setup) and ask before installing it.
- Header tags (`# @name`, `# @version`, `# @config …`, `# @icons …`) must stay at the top of the file: the parser stops reading tags at the first line that is neither blank nor a comment, so they cannot sit below the `import`.
- Anything the user might change is a `# @config` field read with `store.get(key)` — never a hardcoded constant, and never repeat the default in code.
- AWTRIX NG v1.1.1+ has no fixed script-size cap; older limits in the installed skill do not apply to those versions. The shared Berry heap is 96 KB without PSRAM. Installation requires contiguous source memory plus compile headroom (roughly 8 KB); `507` indicates insufficient or fragmented memory. Use minified deployment first, then consider a reboot with device-change permission. Get current source-size statistics from the minifier rather than cached byte counts.
- **Config namespace:** Each script's `@config` keys live in its own app store (`Anothertime.sc` ≠ `Weather.sc`). No prefix needed.

## Troubleshooting references

- **Performance:** Read `docs/agents/berry-performance.md` before writing a per-pixel render loop or promising a frame rate.
- **AWTRIX Hub:** Read `docs/agents/awtrix-hub-publishing.md` before sharing an app on awtrix.de or recording its preview GIF.
- **Tesla:** Read `docs/agents/tesla-mqtt.md` for missing TeslaMate values, subscription changes or display mockups.

## Setup

For a fresh clone or missing AWTRIX skill, follow `README.md#agent-setup`.

## Agent skills

### Issue tracker

**Issues:** Read `docs/agents/issue-tracker.md` when publishing specs, triaging tickets or managing wayfinder dependencies.

### Triage labels

**Labels:** Read `docs/agents/triage-labels.md` before assigning triage roles.

### Domain docs

**Domain:** Read `docs/agents/domain.md` when consuming or creating glossary entries or ADRs.

### GitHub Actions

Preserve SHA-pinned actions, `persist-credentials: false`, explicit least-privilege permissions and environment pass-through for shell inputs when editing `.github/workflows/release.yml` or `.github/workflows/release-validation.yml`. Review action pins periodically; both workflows currently use `ubuntu-24.04` and Node 24-compatible action releases.
