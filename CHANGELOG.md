# Changelog

Established history only. Packages are named `0.1.0-alpha.N[-suffix]`; older candidates are kept in
`E:\DK_Archive\SessionStats\candidates\` and the detailed validation evidence in `...\evidence\`.

## Unreleased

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
