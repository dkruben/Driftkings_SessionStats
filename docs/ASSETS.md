# Graphical assets (Phase 14C)

The premium UI uses 35 transparent PNG files under `src/gameface/assets/`. They are packaged beside `hangar.js` and referenced
only from `widget.css` through `coui://gui/gameface/mods/driftkings_sessionstats/assets/...` URLs. There are no remote requests,
no icon fonts, no CDN and no third-party libraries. PNG is the conservative format: native SVG support in Gameface is not
confirmed.

## Provenance and redistribution

- **Origin:** every image is original to this project. `tools/generate_gui_assets.py` draws each one from geometric primitives
  (polygons, circles, lines, gradients) with Pillow. No third-party artwork, icon set, stock image, font glyph or trademarked
  logo was used or traced, and nothing was downloaded.
- **Author:** the generator and its output were written for the Driftkings project in Phase 14C.
- **Redistribution:** the images are part of the project and ship inside the mod package. The repository has no `LICENSE` file
  yet, so the project's licence (and therefore the licence of these images) is the owner's decision; there is nothing in them
  that restricts redistribution with the mod. The emblem is a Driftkings brand mark and should be treated as the owner's
  trademark artwork.
- **Not included:** no font is packaged or registered: since Phase 16H.5 the text uses the client's own globally registered `Warhelios` family (`font-family: Warhelios`, as the native Gameface views do), with no `@font-face` and no fallback families. Native rendering in a mod view must be confirmed in the client.
- **Reproducibility:** `python tools\generate_gui_assets.py` rewrites the PNG files and `styles/icons.css`;
  `--check` validates the inventory. Pillow is a development dependency only; the build never runs the generator.

## Inventory (explicit in `tools/build_wotmod.py`, `GUI_IMAGE_NAMES`)

| Folder | Files | Used for |
|---|---|---|
| `icons/navigation/` (8) | overview, vehicles, history, finance, each with `_active` | tabs (muted and active variant) |
| `icons/statistics/` (15) | battles, victory, defeat, draw, damage, received, ratio, accuracy, penetration, frags, spotting, assistance, survival, xp, rating | metric cards, result legend, history result |
| `icons/finance/` (9) | credits, ammunition, repairs, consumables, expenses, profit, loss, reserve, coverage | finance cards, expense rows, coverage |
| `images/branding/` (3) | emblem (72x40), header_banner (768x44), card_accent (64x64) | header brand mark and banner, WN8 card corner, empty states |

Icons are 48x48 RGBA in a light premium outline style: a thin, consistent stroke in silver or off-white for the primary form
and one small metallic-orange accent (green for victory and profit, red for defeat, loss and expenses); muted navigation icons are
grey and the active variant is off-white with an orange accent. Each silhouette is distinct (penetration is a plate pierced by
a bolt, damage ratio two opposed arrows, draw two interlocked rings) and legible at 16-24 rendered units. The emblem is a 72x40
sheared DK slash mark in orange with a silver underline; the 768x44 banner carries restrained diagonal metallic streaks. The semantic tones match the Python palette fallbacks; live rating and result
colours still come from Python and are applied by `hangar.js`.

## How they are wired

1. `tools/build_wotmod.py`: `GUI_IMAGE_NAMES` -> `GUI_IMAGES` (archive paths) -> `GUI_ASSETS`; `gui_image_problems()` fails the
   build for a missing, unlisted, non-PNG or oversized (24 KB) file; `verify` checks the packaged bytes and that every
   stylesheet `url()` is a `coui://gui/gameface/` path to a packaged file.
2. `styles/icons.css` (generated): one `.dss-ico-<name>` rule per icon; `core/constants.js` `ICON_NAMES` lists the same names and
   `components/icons.js` `icon()` draws nothing for an unknown name. Tests keep the three in agreement.
3. The offline preview embeds the very same PNG bytes as data URIs (`inline_images`), so the preview, the harness and the package
   consume one set of sources.
