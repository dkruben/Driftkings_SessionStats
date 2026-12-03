# Architecture

SessionStats collects the player's personal battle results from the native client, stores them per realm and account,
computes statistics (WN8, a disabled WNX engine, finance), and shows them in a Gameface hangar panel through DGI.
Module placement is organisational only (Phase 13C): no algorithm was rewritten and no module was split.

## Packages (`src/python/driftkings_sessionstats/`)

```
driftkings_sessionstats/
  __init__.py
  core/          collector.py  activation.py  log.py
  data/          models.py  storage.py  partitioned.py  migration.py  records.py
  native/        battle_adapter.py  native_economics.py  economic_diagnostic.py
  statistics/    metrics.py  ratings.py  sessions.py  finance.py
  view/          contract.py  dgi_contract.py  dgi_ui.py  ui_provider.py
  color_scale/   scale.py  colors_default.json
src/python/gui/mods/mod_driftkings_sessionstats.py     game entry (path unchanged)
```

| Package | Responsibility |
|---|---|
| `core` | `collector.py` (account-scoped collection), `activation.py` (activation policy, pure logic), `log.py` (the shared `LOG`, logger name `[Driftkings SessionStats]`) |
| `data` | `storage.py` (Schema 1 and the façade; recoverable JSON), `partitioned.py` (Schema 2 partitioned store), `migration.py` (resumable Schema 1 to Schema 2), `records.py` (merge rules shared by both schemas), `models.py` (validation at ingestion; leaf module) |
| `native` | `battle_adapter.py` (personal slice of the native results), `native_economics.py` (applied gross and expenses from the processed native representation), `economic_diagnostic.py` (one-shot capture, disabled by default) |
| `statistics` | `metrics.py` (former `statistics.py`), `ratings.py` (expected-value tables, WN8, WNX engine, policy `CONFIRMED_WNX_POLICY = None`), `sessions.py`, `finance.py` (derivation, reconciliation, matched aggregation; net is derived from gross and expenses) |
| `view` | `contract.py` (bounded JSON payloads), `ui_provider.py` (read-side snapshot and operations), `dgi_ui.py` (DGI hangar transport, imported lazily), `dgi_contract.py` (verification of the DGI surface consumed) |
| `color_scale` | `scale.py` (former `color_scale.py`: classification scales and colours), `colors_default.json` (compiled into the package as `color_scale/colors_default.pyc` by the build) |

Import direction (enforced by `tests/test_packages.py`): `data` imports no other package and is the leaf; `statistics` and
`native` import only `data`; `core` imports `data`, `native`, `statistics` and its own `log`; `color_scale` imports only
`core.log`; `view` imports `core`, `data`, `statistics` and `color_scale`. Package `__init__.py` files are docstring-only, so
importing a package never imports its modules. `data.storage` imports `partitioned` and `migration` lazily (inside methods) to avoid
a cycle and to keep Schema 1 start-up light. `color_scale.scale` finds the embedded defaults by name relative to its own
package, so the generated module sits next to it.

Names kept stable for readability: `view.contract` and the tests alias `statistics.metrics` as `statistics` and
`color_scale.scale` as `color_scale`; the aliases are import-level only.

## Gameface (`src/gameface/`)

`hangar.js` is a single ES5 file; `widget.css` is its stylesheet (referenced as `coui://gui/gameface/mods/driftkings_sessionstats/widget.css`);
`driftkings.sessionstats.json` is the DGI descriptor. The panel talks to Python only through DGI. The page expects the
DGI runtime at `coui://gui/gameface/mods/dgi/dgi_runtime.js`; `tools/build_wotmod.py verify` checks both references.

## Runtime archive

The package is a stored ZIP, `net.driftkings.sessionstats.wotmod`: `meta.xml` plus `res/scripts/client/...` (Python 2.7
bytecode) and `res/gui/...`. The mapping from sources to archive paths is the explicit inventory in
`tools/build_wotmod.py` (`PY_MODULES`, `GUI_ASSETS`, `GUI_SOURCES`), which lists every package `__init__` explicitly: the
client's importer does not create namespace packages. The archive carries no readable JSON for the colour defaults; they ship as
`color_scale/colors_default.pyc`, generated from the workspace JSON. The game entry path, the Gameface resource paths, the DGI
descriptor and the storage paths are the runtime contract. The internal Python archive paths changed in Phase 13C (the
sub-package layout), so a package built after 13C is not byte- or path-identical to alpha.10.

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
