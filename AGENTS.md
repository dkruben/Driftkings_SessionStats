# Driftkings SessionStats: agent instructions

World of Tanks client mod: personal battle statistics, a financial view and a Gameface hangar panel. This file is the
authoritative development guide. `docs/ARCHITECTURE.md`, `docs/DEVELOPMENT.md` and `docs/STATUS.md` hold the details.

## Baseline

- Accepted: `0.1.0-alpha.10-finance.1`, `dist\alpha.10-finance.1\`, SHA-256
  `304a196aa8b8fd22af25bb5bd8ffdb47c902ba5298869e9ce06e3f5b0ea2e0c3`. Rollback: `dist\alpha.9-finance.1\`.
- Never overwrite a file in `dist\`. A new candidate is built into `build\` and promoted only after the owner accepts it.

## Layout

- `src/python/driftkings_sessionstats/`: sub-packages `core`, `data`, `native`, `statistics`, `view`, `color_scale` (tree and
  import rules in `docs/ARCHITECTURE.md`); `src/python/gui/mods/`: game entry (path unchanged). Do not create empty future packages.
- `src/gameface/`: ES5 source fragments (`hangar.js` plugin entry, `core/`, `components/`, `views/`, `styles/`) plus the DGI
  descriptor JSON. The runtime `hangar.js` and `widget.css` are assembled from them by `tools/build_wotmod.py` in an explicit
  order and are never committed. `mount()` spans the fragments from `core/shell.js` to `core/lifecycle.js`: they share one closure,
  so keep state inside it, add no globals and no extra loader. Local PNG assets are under `src/gameface/assets` (inventory in
  `tools/build_wotmod.py`, provenance in `docs/ASSETS.md`). The Phase 14C premium UI awaits owner visual approval; it is not in
  any accepted package.
- `tests/`, `tools/build_wotmod.py` (the only build tool), `prototype/` (visual mockups), `docs/`.
- `build/` is temporary output and `dist/` holds accepted packages; both are git-ignored.
- Evidence, old candidates, research and benchmarks live in `E:\DK_Archive\SessionStats` (see `docs/ARCHIVE_INDEX.md`).
  `E:\DK_TMP\SessionStats` is disposable.

## Rules

- Game runtime is Python 2.7. Source must run on 2.7 (tests also run on Python 3). Gameface code is ES5 only.
- The archive paths and the explicit inventory in `tools/build_wotmod.py` are the runtime contract. Adding a module
  means adding it to `PY_MODULES` (every package also needs its `__init__.py` there); the archive import check and
  `tests/test_packages.py` derive from that inventory. Layer rule: `data` is the leaf and imports nothing from the other packages.
- A new Gameface fragment must be listed in `GAMEFACE_ASSEMBLY` at its runtime position. Never edit generated output.
- The repository is public on GitHub (`dkruben/Driftkings_SessionStats`). Never commit player data, diagnostic captures,
  `.wotmod` packages or private information; never push, merge or change remote settings without the owner's approval.
- Do not introduce realm, game-version or build activation gates. The mod works from `mods\<game version>` of any client.
- Keep Schema 1 and Schema 2 compatibility, account and realm isolation, and the `mods\configs\driftkings_sessionstats`
  storage paths. Never write player data from tests; use temporary directories.
- `DIAGNOSTIC_ENABLED` stays `False`. The WNX production policy is `SELECTED_WNX_POLICY = 'radio_track'` (owner-authorized, evidence-supported, NOT publisher-confirmed); stun, smoke and inspire assistance stay excluded unless the owner decides otherwise. Never bundle or commit the WNX expected-value dataset.
- Do not modify SettingsLab or DGI, and do not commit third-party datasets or player data.
- Net credits are derived by Finance from gross and expenses; never persist a reconstructed net as native.
- Progression is a future feature: do not create placeholder modules.

## Work loop

1. Change source. 2. `tools\test.ps1`. 3. Build a candidate with Python 2.7 into `build\`. 4. Report path, size, SHA-256.
5. Installing into a client is the owner's explicit decision, only with the game closed, never automatic.

Reports to the owner are concise and separate verified results from untested scenarios.
