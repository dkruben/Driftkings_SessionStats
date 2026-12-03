# Development

Toolchain: Python 2.7 (`py -2.7`, the game runtime and the only interpreter that may build), Python 3 (tests), Node 20 (Gameface harness).
Run everything from the repository root in PowerShell.

## Test

```powershell
tools\test.ps1
```

Runs the full unittest discovery on Python 2.7 and Python 3 (`PYTHONPATH=src\python`) and the 78-test Gameface harness
(`node tests\test_hangar_harness.js`). Tests use synthetic data and temporary directories only.
A `Storage path validation failed` log line during the run comes from a negative test and is expected.

## Build a candidate

```powershell
py -2.7 tools\build_wotmod.py build --version 0.1.0-alpha.11-finance.1
```

Writes `build\<version>\net.driftkings.sessionstats.wotmod`, then verifies it (exact inventory, ZIP CRC, version, DGI paths,
import check). It refuses to overwrite an existing package. Versions follow `0.1.0-alpha.N[-widget|ui|compat|storage|finance.N]`.
Verify an existing package: `py -2.7 tools\build_wotmod.py verify --version <v> --package <path>`.

To check that a refactor changed nothing, build the baseline version into a temporary directory and compare with
`dist\alpha.10-finance.1`: the 26 archive entries must match and each module must be structurally equal. The compiled files
differ in the pyc timestamp and in `co_filename` (it embeds the source path), so compare code objects, not bytes.

## Accepted packages

`dist\<version>\` holds the package and its `SHA256SUMS.txt`. Copy an accepted candidate there by hand and write the checksum;
never overwrite an existing entry.

## Deploy and rollback (owner-driven)

With the game closed, copy the package to `<game>\mods\<game version>\net.driftkings.sessionstats.wotmod` and confirm its SHA-256.
Rollback is copying the previous package from `dist\` the same way. Do not touch `mods\configs\driftkings_sessionstats`
(player data) when deploying or rolling back. Check `game.log` after a battle: `Native economics ... outcome=ok`, `Result commit ... status=inserted`.
