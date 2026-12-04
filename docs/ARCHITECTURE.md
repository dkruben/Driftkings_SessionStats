# Architecture

SessionStats collects the player's personal battle results from the native client, stores them per realm and account,
computes statistics (WN8, a disabled WNX engine, finance), and shows them in a Gameface hangar panel through DGI.
Module placement is organisational only (Phase 13C): no algorithm was rewritten and no module was split.

## Packages (`src/python/driftkings_sessionstats/`)

```
driftkings_sessionstats/
  __init__.py
  core/          collector.py  activation.py  log.py
  data/          models.py  storage.py  partitioned.py  migration.py  records.py
  native/        battle_adapter.py  native_economics.py  economic_diagnostic.py
  statistics/    metrics.py  ratings.py  sessions.py  finance.py
  view/          contract.py  dgi_contract.py  dgi_ui.py  ui_provider.py
  color_scale/   scale.py  colors_default.json
src/python/gui/mods/mod_driftkings_sessionstats.py     game entry (path unchanged)
```

| Package | Responsibility |
|---|---|
| `core` | `collector.py` (account-scoped collection), `activation.py` (activation policy, pure logic), `log.py` (the shared `LOG`, logger name `[Driftkings SessionStats]`) |
| `data` | `storage.py` (Schema 1 and the façade; recoverable JSON), `partitioned.py` (Schema 2 partitioned store), `migration.py` (resumable Schema 1 to Schema 2), `records.py` (merge rules shared by both schemas), `models.py` (validation at ingestion; leaf module) |
| `native` | `battle_adapter.py` (personal slice of the native results), `native_economics.py` (applied gross and expenses from the processed native representation), `economic_diagnostic.py` (one-shot capture, disabled by default) |
| `statistics` | `metrics.py` (former `statistics.py`), `ratings.py` (expected-value tables, WN8, WNX engine, policy `SELECTED_WNX_POLICY = 'radio_track'`), `sessions.py`, `finance.py` (derivation, reconciliation, matched aggregation; net is derived from gross and expenses) |
| `view` | `contract.py` (bounded JSON payloads), `ui_provider.py` (read-side snapshot and operations), `dgi_ui.py` (DGI hangar transport, imported lazily), `dgi_contract.py` (verification of the DGI surface consumed) |
| `color_scale` | `scale.py` (former `color_scale.py`: classification scales and colours), `colors_default.json` (compiled into the package as `color_scale/colors_default.pyc` by the build) |

Import direction (enforced by `tests/test_packages.py`): `data` imports no other package and is the leaf; `statistics` and
`native` import only `data`; `core` imports `data`, `native`, `statistics` and its own `log`; `color_scale` imports only
`core.log`; `view` imports `core`, `data`, `statistics` and `color_scale`. Package `__init__.py` files are docstring-only, so
importing a package never imports its modules. `data.storage` imports `partitioned` and `migration` lazily (inside methods) to avoid
a cycle and to keep Schema 1 start-up light. `color_scale.scale` finds the embedded defaults by name relative to its own
package, so the generated module sits next to it.

Names kept stable for readability: `view.contract` and the tests alias `statistics.metrics` as `statistics` and
`color_scale.scale` as `color_scale`; the aliases are import-level only.

## Gameface (`src/gameface/`)

The runtime still ships exactly two files, `hangar.js` (one ES5 module with `export default`) and `widget.css` (referenced as
`coui://gui/gameface/mods/driftkings_sessionstats/widget.css`), plus the DGI descriptor `driftkings.sessionstats.json`. Since
Phase 14B they are **assembled** from source fragments; neither runtime file is stored in Git. The panel talks to Python only
through DGI. The page expects the DGI runtime at `coui://gui/gameface/mods/dgi/dgi_runtime.js`; `tools/build_wotmod.py verify`
checks both references.

```
src/gameface/
  hangar.js              native plugin entry: Empty() and `export default` with the async plugin lifecycle (last fragment)
  core/                  constants, layout (module-scope measurement), format, transport (parse, shape check, asset loading),
                         shell (opens mount(): DOM helpers, skeleton, instance state), placement, requests (single-flight),
                         interaction (model inspection, controls), panel (content orchestration, footer), lifecycle (dispose,
                         observers, closes mount())
  components/            card (widget card, painting), icons (PNG icon helper), charts (tick ring, share bar), metrics
                         (columns, cells, headers, stat and hero cards, meters, comparison bar), lists (labels, pagination)
  views/                 overview, vehicles (list and detail), history, finance
  styles/                base (fonts), card, layout (panel frame and bands), components, views (finance), icons (generated
                         image rules), theme (Phase 14C premium layer, loaded last)
  assets/                icons/{navigation,statistics,finance}/ and images/branding/ (35 PNG files, docs/ASSETS.md)
  driftkings.sessionstats.json   DGI descriptor (copied unchanged)
```

Assembly rules (`GAMEFACE_ASSEMBLY` in `tools/build_wotmod.py`): an explicit, ordered list of fragments per runtime file; the
fragments are joined verbatim, with no separator, after LF normalisation; a fragment that is missing, listed twice or not
listed fails the build. The order is the order of the runtime file, so the CSS cascade and the JS declaration order are
preserved. The renderer keeps all instance state in the closure of `mount(window, source)`; `mount()` opens in
`core/shell.js` and closes in `core/lifecycle.js`, so the fragments between them are **source fragments, not modules**: they
are not valid JavaScript on their own, there are no shared globals and no extra runtime loader. The two consumers other than
the package build use the same assembly: the Node harness runs `build_wotmod.py assemble` and the preview imports the
assembler. Phase 14C adds `styles/theme.css` (the premium layer, loaded last so it refines the 14A rules) and the graphical
assets: the package gains 35 PNG entries (`GUI_IMAGES`), checked by `gui_image_problems()` and by `verify`. Charts are plain
boxes (no canvas or SVG): `ring()` draws one hundred rotated hairline ticks (a continuous ring) for the win rate and `shareBar()` splits the verified expenses;
both draw only from real finite values. `transform: rotate()` on the ticks is the one CSS feature not yet confirmed in the game.

## Runtime archive

The package is a stored ZIP, `net.driftkings.sessionstats.wotmod`: `meta.xml` plus `res/scripts/client/...` (Python 2.7
bytecode) and `res/gui/...`. The mapping from sources to archive paths is the explicit inventory in
`tools/build_wotmod.py` (`PY_MODULES`, `GUI_ASSETS`, `GUI_SOURCES`, `GAMEFACE_ASSEMBLY`), which lists every package `__init__` explicitly: the
client's importer does not create namespace packages. The archive carries no readable JSON for the colour defaults; they ship as
`color_scale/colors_default.pyc`, generated from the workspace JSON. The game entry path, the Gameface resource paths, the DGI
descriptor and the storage paths are the runtime contract. The internal Python archive paths changed in Phase 13C (the
sub-package layout), so a package built after 13C is not byte- or path-identical to alpha.10.

## Data (outside the package)

Player data lives in the game installation, not in this repository:
`<game>\mods\configs\driftkings_sessionstats\` with `history\<realm>\<account_id>\` (Schema 1 `battles.json`, or a Schema 2
store: `schema.json` marker, `index.json`, `keys\`, `partitions\YYYY-MM\`, `pending\`), `cache\wn8_expected.json`, and
`diagnostic\` (only while an activation file exists). Realms and accounts are isolated by path.

## Adaptive panel placement (Phase 15C.8)

`core/layout.js` holds two pure-ish helpers and `core/placement.js` applies them; there is no polling, no extra request and no
DOM-scanning framework (one carousel lookup per layout pass, triggered by the existing resize, mutation and ResizeObserver hooks).

1. `measure()` (unchanged) finds the mission column through its `HangarScreen_userMissions_` class and returns the card position:
   left = the column's left edge, top = below the last visible member and the Marks of Gun card.
2. `carouselState()` finds the vehicle carousel the way the native 15C.3 probe did: a node with `data-test-id="vehicle-carousel"`,
   `aria-label="Vehicle carousel"` or a `Page_carousel_` class that has the carousel controls beside it, spanning at least half the
   viewport in its lower half. Result: `found` (one reliable strip, with its real rectangle), `hidden` (the only corroborated
   candidate takes no space) or `unknown` (nothing, an ambiguous pair or an invalid rectangle). It never guesses.
3. `panelGeometry()` computes the rectangle in px from the logical unit (the native scaled rem): right edge = card left - 8 units;
   width = min(900 units, room to the 8 unit viewport margin); bottom = viewport - 8 units, and, for a `found` carousel that
   overlaps the panel span, carousel top - 12 units; height = min(600 units, bottom - top limit); top = min(card top, bottom - height),
   so a panel too tall for the room under the card grows upward, never above the mission column top (or the viewport margin).
   With a `hidden` carousel only the viewport margin applies. With an `unknown` carousel it keeps the Phase 14C size (760 x 480),
   starts at the card and stops 360 units above the viewport bottom (the carousel top was 354 units above the bottom at the native
   2560 x 1440 capture), `data-dss-geometry="fallback"`. Below 420 units of width or 240 units of height the panel is hidden with
   `space_insufficient` or `height_insufficient`; nothing is forced.
4. `placePanel()` writes the rectangle, logs one line per changed geometry, adds `dss-roomy` from 840 units of width (larger text
   steps in `styles/adaptive.css`) and sets `widthExtra` = width - 760 units, which `columnWidth()` shares out to the list columns by
   their `grow` weights (the panel content is rebuilt once when it changes). The carousel node is observed with the existing
   ResizeObserver so a taller carousel moves the panel on the next pass.

Only the 2560 x 1440 measurements (panel 760 x 480 at (1425, 611), carousel top 1086, root font 1px) are native evidence. The
900 x 600 target, the upward growth and the 840 unit text steps have not run in the game.

## Invariants

- Native economics: gross is the sum of `credits`, `originalCreditsToDraw` and `originalCreditsToDrawSquad` of the applied record
  (premium record when the account has any premium, otherwise the base record). Only the squad field may be an integral float
  (normalized to int). Expenses are read from the additional records. Net is derived by Finance, never stored as native.
  Reserve is kept separate from gross and net.
- An expense conflict between a stored raw value and the native value withholds the gross.
- `total_xp` is the avatar-record xp, not the final applied experience (manageable XP is not captured).
- WNX uses the owner-authorized `radio_track` assistance policy (radio + tracking; stun, smoke and inspire excluded) and a locally supplied expected-value table; without a compatible table it is unavailable. Missing values are never treated as zero.
