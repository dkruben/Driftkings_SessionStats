# Archive index

Where material that left the workspace in Phase 13B now lives. Nothing was deleted: every file was copied, its
SHA-256 compared with the original, and only then was the original removed. The durable archive has its own
`SHA256SUMS.txt` (61 files) at its root. A copy of this index is kept at `E:\DK_Archive\SessionStats\ARCHIVE_INDEX.md`.

- Durable archive: `E:\DK_Archive\SessionStats` (never subject to temporary cleanup).
- Regenerable cache: `E:\DK_TMP\SessionStats` (safe to delete).

The historical evidence documents were moved unchanged. They refer to the old workspace paths (`build\phase...`,
`prototypes\...`, `rollback\...`, `mod\res\...`); use the table below to translate.

## Durable archive

| Original path (workspace) | New location | Notes |
|---|---|---|
| `build\phase3b\*` (alpha.1 to alpha.5-ui.4, 10 packages) | `candidates\phase3b\` | historical candidates |
| `build\phase6\alpha.6-compat.1` | `candidates\phase6\` | the package installed before the Phase 8B storage work |
| `build\phase8a\alpha.7-storage.1` | `candidates\phase8a\` | |
| `build\phase8a2\alpha.7-storage.2` | `candidates\phase8a2\` | |
| `build\phase10e\alpha.8-finance.1` | `candidates\phase10e\` | |
| `build\phase11a\alpha.8-finance.1-diag.1` | `candidates\phase11a\` | **DO NOT INSTALL**: diagnostic enabled (marker file next to the package) |
| `build\phase12b\alpha.9-finance.1` | `candidates\phase12b\` | rollback; also in `dist\` of the workspace |
| `build\phase12e\alpha.10-finance.1` | `candidates\phase12e\` | accepted baseline; also in `dist\` of the workspace |
| `rollback\phase8b-preinstall\*` | `rollback\phase8b-preinstall\` | contains real player histories and caches; never commit |
| `docs\PHASE_5_VALIDATION.md` | `evidence\PHASE_5_VALIDATION.md` | validation log, Phases 5 to 12E |
| `docs\PHASE_3B_HOTFIX.md`, `docs\PHASE_3B_RUNTIME.md` | `evidence\` | |
| `README.md` (Phase 2 text, Portuguese; first 80 lines only) | `evidence\README_phase2_lines_1-80.md` | the original file was replaced before it was archived; only lines 1 to 80 were recovered from a session transcript, the remaining lines are lost |
| `research\wnx_external\*` | `research\wnx_external\` | third-party WNX dataset; not redistributable by this project |
| `prototypes\storage_schema2\*` | `benchmarks\storage_schema2\` | Schema 2 prototype and benchmark results |
| `prototypes\dssbench\*` except `build\` and `.pytest_cache\` | `benchmarks\dssbench\` | sources, tests, snapshot and result JSON |

## Regenerable cache (`E:\DK_TMP\SessionStats`)

| Original path | New location |
|---|---|
| `prototypes\dssbench\build\*.wotmod` (bench.3, bench.4, bench.5) | `dssbench-regenerable\build\` |
| `prototypes\dssbench\tests\.pytest_cache\*` | `dssbench-regenerable\pytest_cache\` |
| Phase 13B architecture-equivalence build | `equivalence-phase13b\` |

## Stayed in the workspace

- `prototype\` keeps the two HTML mockups.
- `docs\BATTLE_COLLECTOR.md` (native contract analysis, Portuguese, unchanged) stays as a reference.
- `dist\` holds the accepted alpha.10 and the alpha.9 rollback.
