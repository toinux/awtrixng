# Sharing an app on AWTRIX Hub

How to prefill an AWTRIX Hub (https://awtrix.de) listing for an app in this repo. LavaLamp was the first one shared this way, then OmaClock (Dec 2026).

**The user publishes.** The agent prefills the form and stops before **Publish script**. Clicking it, or any other action that puts the listing online, belongs to the user alone.

## 1. Check for name collisions

Search the Hub for the app's name and theme: `https://awtrix.de/scripts/all?query=<term>&page=N` (the `/scripts` landing page only shows a selection). Unknown terms fall back to fuzzy matches, so also search the app's genre (for example `clock`). If a similar script exists, give the user its link and how it differs from ours, so they can rename or sharpen the pitch. Example: a "Lava Lamp" by goldstrike053 already existed when LavaLamp was shared.

## 2. Build the artifacts

```sh
awtrix-cli minify --force apps/<app>/src/<app>.ax                  # the Hub gets the minified file
tools/hub-gif.py --sizes 52x16,32x8 --out /tmp/<dir> <app>         # one GIF per size, 6 s
tools/hub-gif.py --sizes 52x16,32x8,56x16 --variants apps/<app>/hub-variants.json --out /tmp/<dir> <app>
```

- `hub-gif.py` renders an LED grid: each pixel is a 14 px LED on a 2 px black grid (832x256 for 52x16), and unlit LEDs stay dim grey so the grid shows on black. The user prefers this look (like [Bluesound](https://awtrix.de/script/gX6rcOCUM62k)) over native-size or plain upscaled GIFs (like [Santa Flyby](https://awtrix.de/script/3zJ0uhnBHtOU)).
- It records the screen API at 20 fps, with every sim of one size running in parallel, and fails if another app took the screen.
- The Hub rejects GIFs longer than 10 s or larger than 8 MB. A 6 s LED GIF weighs 0.1–0.8 MB.
- `--config '{"pal":"ember"}'` applies `@config` values before recording. The simulator's random sequence repeats run after run, so vary `--warmup` (e.g. 4, 37, 70…) to catch different moments.
- `--variants FILE` records one GIF per entry (`name`, `config`, optional `time`) and size into `<out>/<size>/`; `--only 01,09` keeps the entries whose name starts with those prefixes. `apps/omaclock/hub-variants.json` is the set used for the OmaClock listing.
- **Clocks:** `time: "09:59"` (or `--time`) shows that time and the next minute ~2 s into the recording. The tool shifts the simulator with a whole-minute POSIX `tz` (`PUT /api/v1/system`) and waits for the next real UTC minute, because the clock apps animate on `epoch_ms % 60000`. Pick times that change several digits (09:59, 23:59, 18:59).
- Offer a choice: build an HTML page with every GIF, a radio button for the cover and checkboxes for extra pictures, and let the user pick.
- Look at a few frames before uploading (`ffmpeg … -vf "select=…,tile=1xN"`): the animation should be settled, and a timed recording should show the minute change.
- The browser can only upload from under `/tmp`. Copy the minified file there as `<app>.ax`, because the upload button only accepts `.ax`, `.xml`, `.json` and `.yaml`.

## 3. Write the listing

Write it in English, modelled on the most-installed scripts (Galadril's Pixel Aquarium, Pixel Fireplace and Plasma):

- **Short description** (255 chars max, shown in the listing): one concrete sentence about what happens on screen.
- **Description** (Markdown):
  1. Bold title.
  2. A one-line blockquote hook.
  3. `**Panels:** … · **Needs:** …` (for example, no account, no network).
  4. `### What it is`: how it works, in plain words.
  5. `### What to watch for`: 2–4 moments worth noticing.
  6. A section on panel sizes, if the app scales.
  7. `### Settings`: a table of every `# @config` field with its default, or "Nothing to set."
  8. `### Source`: github.com/toinux/awtrixng (public repo).
- Flag any claim you could not check (a frame rate from the README, for example), because the simulator does not measure device speed.

## 4. Prefill the form with the browse MCP

Form: `https://awtrix.de/new/script` (the user is already logged in).

| Field | Selector / action |
|---|---|
| Website | Honeypot: leave empty |
| Name | `#name`: the `# @name` value |
| Short description | `#short_description` |
| Description and setup | `#long_description` |
| Topic | `#category`: for example `animations`. Values: `smarthome`, `social`, `news`, `gaming`, `animations`, `multimedia`, `useless`, `misc`. There is no clock topic; most clocks use `misc`. There are three `<select>`s, so use the id |
| Code | `upload` on `#variant-0-code_upload` with `/tmp/…/<app>.ax`. Check that `#variant-0-code` holds the minified byte count |
| Made for / Needs | Leave "Every clock" and nothing extra unless the app needs TC002 or specific hardware |
| Cover picture | `upload` on the **Cover picture** button ref. `#cover_image` itself is disabled |
| More pictures | `upload` on the **Drop pictures here or choose files** button ref, several files at once. **6 at most**: tell the user which ones were left out |

To swap pictures, click the **Remove <file>** buttons, then upload again. Check with a screenshot of the bottom of the page and of the gallery-card preview. Leave the tab open for the user's review.
