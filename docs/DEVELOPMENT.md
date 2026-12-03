# Development

Toolchain: Python 2.7 (`py -2.7`, the game runtime and the only interpreter that may build), Python 3 (tests), Node 20 (Gameface harness).
Run everything from the repository root in PowerShell.

## Test

```powershell
tools\test.ps1
```

Runs the full unittest discovery on Python 2.7 and Python 3 (`PYTHONPATH=src\python`; 352 tests each since Phase 15D (Python 3 skips the two throwaway-package build tests, which need Python 2.7)) and the
119-test Gameface harness (`node tests\test_hangar_harness.js`, which needs a `python` or `py` on the PATH, or `DSS_PYTHON`, to
assemble the Gameface sources). `tests\test_packages.py` checks the package tree, imports every module alone in a fresh
interpreter, the shared logger, the lazy storage imports, the layer rules and the build inventory.
`tests\test_gameface_assembly.py` checks the Gameface fragment inventory, the runtime order, line-ending independence and that the
assembled files equal the pinned Phase 14A bytes (update the pin deliberately when a phase changes the Gameface output).
Tests use synthetic data and temporary directories only.

## Gameface sources

Edit the fragments under `src/gameface`; never edit or commit an assembled file. Assemble the two runtime files (Python 2.7 or 3):

```powershell
python tools\build_wotmod.py assemble --output-dir build\gameface     # writes hangar.js and widget.css
```

The package build, the Node harness and `prototype\build_ui_preview.py` all call the same assembler. A new fragment must be added
to `GAMEFACE_ASSEMBLY` at the right position (the position is the runtime order); the build and `test_gameface_assembly.py` fail
for a fragment that is missing, duplicated or unlisted. `.gitattributes` keeps the fragments LF; the assembler normalises anyway.
Images live in `src/gameface/assets` and are listed in `GUI_IMAGE_NAMES`; redraw them with
`python tools\generate_gui_assets.py` (Pillow, development only; see `docs/ASSETS.md`).
To check a refactor, compare the SHA-256 of the assembled files with the previous phase's output (the pin in the test).
A `Storage path validation failed` log line during the run comes from a negative test and is expected.

## Build a candidate

```powershell
py -2.7 tools\build_wotmod.py build --version 0.1.0-alpha.11-finance.1
```

Writes `build\<version>\net.driftkings.sessionstats.wotmod`, then verifies it (exact inventory, ZIP CRC, version, DGI paths,
import check). The import check imports every production package and module from the archive and proves the colour defaults come
from the embedded `color_scale.colors_default` module and equal the source JSON, and the packaged `hangar.js` and `widget.css`
must equal the assembled sources. It refuses to overwrite an existing package. Versions follow `0.1.0-alpha.N[-widget|ui|compat|storage|finance.N]`.
Verify an existing package: `py -2.7 tools\build_wotmod.py verify --version <v> --package <path>`.

To check a refactor, build into a temporary directory (for example `E:\DK_TMP\SessionStats\<name>`), never into `dist\`.
Compiled files differ in the pyc timestamp and in `co_filename` (it embeds the source path), so compare code objects, not
bytes. Since Phase 13C the internal archive paths differ from alpha.10 on purpose (sub-packages), so alpha.10 can no longer be
compared entry by entry; compare module code objects through the mapping in `docs/ARCHITECTURE.md` instead.

## UI preview (no game needed)

```powershell
python prototype\build_ui_preview.py        # writes prototype\ui_preview.html (real hangar.js and widget.css, synthetic data)
```

Open it in a browser; URL parameters `scenario`, `view`, `period`, `scale`, `open` select the state (`scroll=N` scrolls the panel
content, `measure=1` overlays the list of clipped labels). Package images are embedded as data URIs from the same files. It renders in Chromium,
not Gameface, and its screenshots are in `prototype\ui_preview_screens\`.
The preview is native-geometry aware (Phase 15C.8): the unit is scale x window height / 1440, the mission column ends at 603 and the
carousel is 354 units high (`?carousel=single|double|none`, `?geom=1` prints the panel rectangle, carousel clearance and remaining
scroll as JSON in the page title). That geometry is synthetic apart from the 2560 x 1440 native measurements in
`docs/ARCHITECTURE.md`. Visual references (`prototype/modern_reference/`) and the side-by-side comparison sheets
(`prototype/ui_preview_screens/14c/comparisons/`) are local-only: they contain third-party reference artwork, are listed in
`.gitignore` and must not be committed. The standalone synthetic UI screenshots in `prototype/ui_preview_screens/` are tracked.

## Accepted packages

`dist\<version>\` holds the package and its `SHA256SUMS.txt`. Copy an accepted candidate there by hand and write the checksum;
never overwrite an existing entry.

## Deploy and rollback (owner-driven)

With the game closed, copy the package to `<game>\mods\<game version>\net.driftkings.sessionstats.wotmod` and confirm its SHA-256.
Rollback is copying the previous package from `dist\` the same way. Do not touch `mods\configs\driftkings_sessionstats`
(player data) when deploying or rolling back. Check `game.log` after a battle: `Native economics ... outcome=ok`, `Result commit ... status=inserted`.
