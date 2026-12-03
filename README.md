# Driftkings SessionStats

A standalone World of Tanks client mod. It collects the player's personal battle results from the native client, stores them per
realm and account, and shows statistics (WN8, finance) in a Gameface hangar panel through DGI. It works independently of SettingsLab.

- Runtime: Python 2.7 inside the game, ES5 Gameface UI, package `net.driftkings.sessionstats.wotmod`.
- Accepted baseline: `0.1.0-alpha.10-finance.1` (see `docs/STATUS.md`).
- Game: World of Tanks 2.4.2.1; installed under `mods\<game version>`.

## Quick start

```powershell
tools\test.ps1                                                      # Python 2.7, Python 3 and the Gameface harness
py -2.7 tools\build_wotmod.py build --version 0.1.0-alpha.11-finance.1   # candidate in build\<version>
```

## Documentation

| File | Content |
|---|---|
| `AGENTS.md` | rules for contributors and AI agents (`CLAUDE.md` points to it) |
| `docs/ARCHITECTURE.md` | modules, runtime archive, data layout, invariants |
| `docs/DEVELOPMENT.md` | test, build, deploy and rollback commands |
| `docs/STATUS.md` | accepted baseline, validated results, NOT TESTED scenarios, limitations |
| `CHANGELOG.md` | version history |
| `docs/ARCHIVE_INDEX.md` | where old candidates, evidence and research were moved |
| `docs/BATTLE_COLLECTOR.md` | native battle-results contract analysis (Portuguese, historical) |

Source layout: `src/python` (package `driftkings_sessionstats` with `core`, `data`, `native`, `statistics`, `view`, `color_scale`), `src/gameface` (fragments assembled by the build tool), `tests`, `tools`, `prototype`.
