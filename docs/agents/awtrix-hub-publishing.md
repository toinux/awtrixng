# Sharing an app on AWTRIX Hub

How to prefill an AWTRIX Hub (https://awtrix.de) listing for an app in this repo. LavaLamp was the first one shared this way (Dec 2026).

**The user publishes.** The agent prefills the form and stops before **Publish script**. Clicking it, or any other action that puts the listing online, belongs to the user alone.

## 1. Check for name collisions

Search the Hub for the app's name and theme (`https://awtrix.de/scripts`, search box). If a similar script exists, give the user its link and how it differs from ours, so they can rename or sharpen the pitch. Example: a "Lava Lamp" by goldstrike053 already existed when LavaLamp was shared.

## 2. Build the artifacts

```sh
awtrix-cli minify --force apps/<app>/src/<app>.ax   # the Hub gets the minified file
tools/hub-gif.sh <app>                              # 52x16 cover GIF, 9 s
tools/hub-gif.sh --size 32x8 <app>                  # 32x8 extra picture
```

- Upload GIFs at native panel size. The Hub draws native-size images inside its own LED mockup ("On an AWTRIX display"), so an upscaled or LED-styled GIF looks worse there.
- The Hub rejects GIFs longer than 10 s or larger than 8 MB.
- `--config '{"pal":"ember"}'` applies `@config` values before recording, e.g. one GIF per palette. The simulator's random sequence repeats run after run, so vary `--warmup` (e.g. 4, 37, 70…) to catch different moments.
- The 52x16 GIF goes in as the cover because it shows more of the animation; the 32x8 one goes in as an extra picture.
- Look at a few frames before uploading: the animation should be settled, with no transition or other app on screen. `hub-gif.sh` fails if another app took the screen.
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
| Topic | `#category`: for example `Animations`. There are three `<select>`s, so use the id |
| Code | `upload` on `#variant-0-code_upload` with `/tmp/…/<app>.ax`. Check that `#variant-0-code` holds the minified byte count |
| Made for / Needs | Leave "Every clock" and nothing extra unless the app needs TC002 or specific hardware |
| Cover picture | `upload` on the **Cover picture** button ref. `#cover_image` itself is disabled |
| More pictures | `upload` on the **Drop pictures here or choose files** button ref |

To swap pictures, click the **Remove <file>** buttons, then upload again. Check with a screenshot of the bottom of the page and of the gallery-card preview. Leave the tab open for the user's review.
