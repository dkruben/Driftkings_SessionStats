# Changelog

Established history only. Packages are named `0.1.0-alpha.N[-suffix]`; older candidates are kept in
`E:\DK_Archive\SessionStats\candidates\` and the detailed validation evidence in `...\evidence\`.

## Unreleased

- Phase 18 closed (Phase 18.10): `0.1.0-alpha.13-wnx.2` (494,977 B, 68 entries) with the local-only WNX dataset passed the owner's final native checks and the technical verification (no tracebacks, clean DGI disposal, normal exit, storage preserved). WNX implementation, `radio_track` policy, rounding and the nine-band colour scale are frozen. The WNX dataset terms remain unresolved and the dataset stays out of the repository and packages.
- WNX colours (Phase 18.8, candidate `0.1.0-alpha.13-wnx.2` built, not installed): the WNX rating uses the nine discrete bands of the released Driftkings SettingsLab 0.1.10 palette (`wnx_9` in `colors_default.json`; negative valid values clamp to the first band, unavailable WNX is `#CCCCCC`) instead of the WN8 `rating_10` scale. Python-only change (`color_scale/scale.py`, `colors_default.json`); WN8, the WNX formula, the dataset checks, JS and CSS are unchanged.
- WNX (Phase 18.2, candidate `0.1.0-alpha.13-wnx.1` built, not installed): WNX is calculated with the owner-authorized `radio_track` assistance policy (radio + tracking; stun, smoke and inspire excluded; publisher clarification pending) over a locally supplied expected-value dataset (not bundled, no automatic download), reusing the validated engine, rounding by scope, explicit coverage and dataset/formula/policy identity; unavailable without a compatible dataset. `tools/import_wnx_dataset.py` imports a local file. WN8 unchanged.
- Phase 17 closed (Phase 17.9): DSS `0.1.0-alpha.12-ui.8` (492,980 B, SHA-256 `164616a0...e514`) and DGI poc.16 accepted as the internal functional baseline for continued development after owner-confirmed native NA validation; not a public release or WGMods submission. Automated: Python 2.7 353 OK, Python 3 353 OK (2 skipped), Node harness 127/127, assembly OK. Documented limitations unchanged (see docs/STATUS.md). Next phase: WNX.
- Listener cleanup (Phase 17.8, candidate `0.1.0-alpha.12-ui.8` installed, native smoke test pending): disposing the widget now also removes the search-input `input` listener. History pagination of ui.7 (11 rows) was owner-confirmed natively.
- History pagination (Phase 17.7, candidate `0.1.0-alpha.12-ui.7` installed, native acceptance pending): the History view shows 11 battles per page instead of 8, filling the previously unused space above the pager without enlarging the panel or shrinking rows; Vehicles and Finance keep 8. Frontend-only (`HISTORY_PAGE`); backend limit and 60 KiB payload budget unchanged. Synthetic tests only; the ui.6 native session (clean) is the previous evidence; accepted functional baseline remains alpha.10-finance.1.
- Mouse wheel direction (Phase 17.6, candidate `0.1.0-alpha.12-ui.6` installed, native scroll acceptance pending): the panel content now scrolls with an explicit wheel handler using the native Gameface convention (wheel-up toward the top, wheel-down toward the end); no other change. 125 harness tests.
- Phase 17.4 (candidate `0.1.0-alpha.12-ui.5` built and installed on NA in Phase 17.5, pending native acceptance): the Vehicles-list win-rate text and the vehicle-detail win-rate label use the same readable colour lift as the Overview ring (classification and thresholds unchanged); the tick ring label of the vehicle detail is 14rem so `100.0%` stays inside the ring. 124 harness tests.
- Vehicle detail portraits (Phase 17.3, included in ui.5): descriptors containing `-` (T-28) are resolved with both the underscore and the dash spelling of the native file name; the T-28 detail view no longer falls back to the generic image once built. Test added to the Gameface harness (123 tests).
- Final native UI refinements (Phase 17.1, candidate `0.1.0-alpha.12-ui.4` built; installed on NA in Phase 17.2 and awaiting final native visual validation; NOT validated, NOT promoted): win-rate ring label centred on the ring axis, 16-unit text and a readable lift of dark classification colours (same hue); History date above time and Finance Vehicle profitability value above its coverage in flex columns (block spans inside the span cell ran together); detail portrait drawn at 0.72 of the 190x152 artwork, centred on the median opaque area. Statistics, economics, persistence and the WN8 badge are unchanged.

- Gameface compatibility corrections (Phases 16H.2/16H.3, source only, not built or installed): the client rejects `display: inline-block`, `max-width: none` and dashed borders, so the state chip, icon, chip, class and vehicle rules use supported values, long vehicle names use `max-width: 100%`, solid borders replace the dashed ones, and the WN8 chip outside Overview sizes to its text. Phase 16H.5 also drops the DSS-specific `DSSWarhelios` `@font-face` (`styles/base.css`) and uses the client's native `Warhelios` family. These corrections and the font change are in `0.1.0-alpha.12-ui.3`, installed on NA in Phase 16H.6.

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
