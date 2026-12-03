# Architecture

SessionStats collects the player's personal battle results from the native client, stores them per realm and account,
computes statistics (WN8, a disabled WNX engine, finance), and shows them in a Gameface hangar panel through DGI.
The Python package is flat on purpose: module names are import paths used by the entry module, the build and the tests.

## Modules (`src/python/driftkings_sessionstats/`)

| Responsibility | Modules |
|---|---|
| Entry and lifecycle | `gui/mods/mod_driftkings_sessionstats.py` (game entry), `collector.py` (account-scoped collection, owns `LOG`), `activation.py` (activation policy, pure logic) |
| Native integration | `battle_adapter.py` (personal slice of the native results), `native_economics.py` (applied gross and expenses from the processed native representation), `economic_diagnostic.py` (one-shot capture, disabled by default) |
| Storage | `storage.py` (Schema 1 and the façade; recoverable JSON), `partitioned.py` (Schema 2 partitioned store), `migration.py` (resumable Schema 1 to Schema 2), `records.py` (merge rules shared by both schemas), `models.py` (validation at ingestion; leaf module) |
| Statistics | `statistics.py`, `ratings.py` (expected-value tables, WN8, WNX engine, policy `CONFIRMED_WNX_POLICY = None`), `sessions.py` |
| Finance | `finance.py` (derivation, reconciliation, matched aggregation; net is derived from gross and expenses) |
| Bridge | `contract.py` (bounded JSON payloads), `ui_provider.py` (read-side snapshot and operations), `dgi_ui.py` (DGI hangar transport, imported lazily), `dgi_contract.py` (verification of the DGI surface consumed) |
| Configuration | `color_scale.py` (classification scales and colours), `colors_default.json` (compiled into the package as `colors_default.pyc` by the build) |

Import direction: `models` is the leaf. `storage` imports `partitioned` and `migration` lazily to avoid a cycle.
`color_scale` and `dgi_ui` import `LOG` from `collector`.

## Gameface (`src/gameface/`)

`hangar.js` is a single ES5 file; `widget.css` is its stylesheet (referenced as `coui://gui/gameface/mods/driftkings_sessionstats/widget.css`);
`driftkings.sessionstats.json` is the DGI descriptor. The panel talks to Python only through DGI. The page expects the
DGI runtime at `coui://gui/gameface/mods/dgi/dgi_runtime.js`; `tools/build_wotmod.py verify` checks both references.

## Runtime archive

The package is a stored ZIP, `net.driftkings.sessionstats.wotmod`: `meta.xml` plus `res/scripts/client/...` (Python 2.7
bytecode) and `res/gui/...`. The mapping from sources to archive paths is the explicit inventory in
`tools/build_wotmod.py` (`PY_MODULES`, `GUI_ASSETS`, `GUI_SOURCES`). The archive paths are the runtime contract.

## Data (outside the package)

Player data lives in the game installation, not in this repository:
`<game>\mods\configs\driftkings_sessionstats\` with `history\<realm>\<account_id>\` (Schema 1 `battles.json`, or a Schema 2
store: `schema.json` marker, `index.json`, `keys\`, `partitions\YYYY-MM\`, `pending\`), `cache\wn8_expected.json`, and
`diagnostic\` (only while an activation file exists). Realms and accounts are isolated by path.

## Invariants

- Native economics: gross is the sum of `credits`, `originalCreditsToDraw` and `originalCreditsToDrawSquad` of the applied record
  (premium record when the account has any premium, otherwise the base record). Only the squad field may be an integral float
  (normalized to int). Expenses are read from the additional records. Net is derived by Finance, never stored as native.
  Reserve is kept separate from gross and net.
- An expense conflict between a stored raw value and the native value withholds the gross.
- `total_xp` is the avatar-record xp, not the final applied experience (manageable XP is not captured).
- WNX is off until a methodology is confirmed. Missing values are never treated as zero.
