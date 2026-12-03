# Development

Toolchain: Python 2.7 (`py -2.7`, the game runtime and the only interpreter that may build), Python 3 (tests), Node 20 (Gameface harness).
Run everything from the repository root in PowerShell.

## Test

```powershell
tools\test.ps1
```

Runs the full unittest discovery on Python 2.7 and Python 3 (`PYTHONPATH=src\python`; 328 tests each since Phase 13C) and the
85-test Gameface harness (`node tests\test_hangar_harness.js`). `tests\test_packages.py` checks the package tree, imports every
module alone in a fresh interpreter, the shared logger, the lazy storage imports, the layer rules and the build inventory.
Tests use synthetic data and temporary directories only.
A `Storage path validation failed` log line during the run comes from a negative test and is expected.

## Build a candidate

```powershell
py -2.7 tools\build_wotmod.py build --version 0.1.0-alpha.11-finance.1
```

Writes `build\<version>\net.driftkings.sessionstats.wotmod`, then verifies it (exact inventory, ZIP CRC, version, DGI paths,
import check). The import check imports every production package and module from the archive and proves the colour defaults come
from the embedded `color_scale.colors_default` module and equal the source JSON. It refuses to overwrite an existing package. Versions follow `0.1.0-alpha.N[-widget|ui|compat|storage|finance.N]`.
Verify an existing package: `py -2.7 tools\build_wotmod.py verify --version <v> --package <path>`.

To check a refactor, build into a temporary directory (for example `E:\DK_TMP\SessionStats\<name>`), never into `dist\`.
Compiled files differ in the pyc timestamp and in `co_filename` (it embeds the source path), so compare code objects, not
bytes. Since Phase 13C the internal archive paths differ from alpha.10 on purpose (sub-packages), so alpha.10 can no longer be
compared entry by entry; compare module code objects through the mapping in `docs/ARCHITECTURE.md` instead.

## UI preview (no game needed)

```powershell
python prototype\build_ui_preview.py        # writes prototype\ui_preview.html (real hangar.js and widget.css, synthetic data)
```

Open it in a browser; URL parameters `scenario`, `view`, `period`, `scale`, `open` select the state. It renders in Chromium,
not Gameface, and its screenshots are in `prototype\ui_preview_screens\`.

## Accepted packages

`dist\<version>\` holds the package and its `SHA256SUMS.txt`. Copy an accepted candidate there by hand and write the checksum;
never overwrite an existing entry.

## Deploy and rollback (owner-driven)

With the game closed, copy the package to `<game>\mods\<game version>\net.driftkings.sessionstats.wotmod` and confirm its SHA-256.
Rollback is copying the previous package from `dist\` the same way. Do not touch `mods\configs\driftkings_sessionstats`
(player data) when deploying or rolling back. Check `game.log` after a battle: `Native economics ... outcome=ok`, `Result commit ... status=inserted`.
