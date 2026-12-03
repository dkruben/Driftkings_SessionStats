# Changelog

Established history only. Packages are named `0.1.0-alpha.N[-suffix]`; older candidates are kept in
`E:\DK_Archive\SessionStats\candidates\` and the detailed validation evidence in `...\evidence\`.

## Unreleased

- Alpha.12 final visual candidate `0.1.0-alpha.12-ui.2` (Phase 16C): packages the Phase 16B refinement and two corrections from native screenshots (win-rate text size inside the ring, History date/time spacing). Awaiting native validation.

- Visual refinement (Phase 16B, not in any package): calmer WN8 card, secondary rating-coverage footer, clearer table headers, contour plate and refined vehicle detail header, quieter Finance expense bar and helper text, History spacing and statistic hierarchy (five presentation class hooks in `views/history.js`). CSS and class hooks only; the output pins are updated.

- Alpha.12 candidate `0.1.0-alpha.12-ui.1` (Phase 16A): packages the Phase 15C work (native artwork, SVG ring, adaptive panel) after the Phase 15D
  review; one CSS correction keeps the win-rate percentage inside its ring. Awaiting native validation.

- Adaptive panel layout (Phase 15C.8, not in any package): the panel is placed from measured rectangles. Preferred size 900 x 600
  logical units (experimental), growing upward from the card, a 12 unit clearance above a measured carousel (the confirmed 5 px
  overlap of the 760 x 480 panel is corrected), a conservative 760 x 480 fallback when the carousel cannot be measured, weighted
  list column widths and roomy text steps for wide panels, shorter period and pager bands. New `styles/adaptive.css`; the output
  pins are updated again; harness fixtures gained a carousel and 9 geometry tests were added. Python, DGI and SettingsLab untouched.

- Premium visual refinement (Phase 14C, second pass): DK slash emblem and DRIFTKINGS MODS wordmark, lighter outline icon family
  (35 PNG files regenerated, same names), full-width segmented tabs in the order Overview, Vehicles, Finance, History, grouped period
  selector with a real battle-count summary, a "Current" scope chip (no live claim), sentence-case denser cards, a continuous 100-tick
  green win-rate ring, a more prominent WN8 card whose accent follows the Python classification colour, per-metric coverage captions
  on the Finance headline cards. Overview trend and recent-battles panel deferred (needs a second History request or a Python change).
  Presentation-only harness adjustments: tab order, ring tick count and colour; two tests added. Output pins updated again.

- Premium UI (Phase 14C): branded header and emblem, dark graphite surfaces with metallic orange accents, hero cards (battle
  results, win-rate tick ring, WN8 card, WNX disabled), icons on every metric, expense distribution bar, class chips and result
  icons in lists, empty-state emblem. 35 original PNG assets (`src/gameface/assets`, `docs/ASSETS.md`, generator
  `tools/generate_gui_assets.py`), new fragments `components/icons.js`, `components/charts.js`, `styles/icons.css`,
  `styles/theme.css`, builder image inventory. Gameface output pins updated deliberately; two harness assertions adjusted (brand mark
  and win-rate meter became the emblem image and the ring) and 16 harness tests plus 8 Python tests added. Python, storage,
  finance and rating code are unchanged. Not packaged or installed; awaiting owner visual approval.

- Gameface source organisation (Phase 14B): `hangar.js` and `widget.css` are split into fragments under `src/gameface/{core,components,views,styles}`
  and assembled by `tools/build_wotmod.py` (`GAMEFACE_ASSEMBLY`, `assemble` command). The assembled runtime files are byte-identical
  to Phase 14A; the package build, the harness and the offline preview consume the same assembly. New
  `tests/test_gameface_assembly.py`. No visual or behavioural change.

- Internal package refactoring (Phase 13C): `driftkings_sessionstats` is split into `core`, `data`, `native`, `statistics`, `view`
  and `color_scale` (`statistics.py` became `statistics/metrics.py`, `color_scale.py` became `color_scale/scale.py`, the logger moved
  to `core/log.py` with the same name). No functional change. The build inventory lists every package `__init__`, the archive
  import check imports every production module and checks the embedded colour defaults. The game entry path is unchanged;
  internal archive paths differ from alpha.10. New `tests/test_packages.py`.
- Modern Gameface UI (Phase 14A): redesigned Overview, Vehicles, History and Finance views and an offline preview. Awaiting owner
  visual approval; not part of any accepted package.
- Repository reorganised (Phase 13B): sources under `src/python` and `src/gameface`, one build tool, `tools/test.ps1`, `dist/` for accepted
  packages, documentation added, local Git repository initialised. No functional change. A build of version
  `0.1.0-alpha.10-finance.1` from the new layout has the same 26 archive entries, identical metadata and Gameface assets, and
  structurally equivalent Python 2.7 bytecode (the compiled files differ only in the pyc timestamp and `co_filename`).

## 0.1.0-alpha.10-finance.1 (accepted baseline)

- Native economics: the squad coefficient (`originalCreditsToDrawSquad`) may be an integral float; it is normalized to an integer.
  Fractional floats, NaN, infinities, booleans and strings are still rejected.
- The applied variant is recorded as soon as it is selected, so a later failure still reports it.
- An expense conflict between a stored raw value and the native value withholds the gross.
- Validated on NA (Phase 12F).

## 0.1.0-alpha.9-finance.1 (rollback)

- Native Economic Adapter: reads gross and expenses from the processed native financial representation. Installed on NA and EU under
  `mods\2.4.2.1`. Its first NA battle exposed the integral-float defect fixed in alpha.10.

## 0.1.0-alpha.8-finance.1 and alpha.8-finance.1-diag.1

- Financial contract, engine and Finance tab. The `-diag.1` package enabled the one-shot economic diagnostic and is archived as DO NOT INSTALL.

## 0.1.0-alpha.7-storage.1 and alpha.7-storage.2

- Schema 2 partitioned storage with a resumable migration from Schema 1.

## 0.1.0-alpha.6-compat.1

- Client compatibility candidate (installed on both clients before the storage work).

## 0.1.0-alpha.1 to alpha.5-ui.4

- Collector, storage hotfix (alpha.2), widget and UI iterations. See the archived packages and `evidence\PHASE_3B_*.md`.
