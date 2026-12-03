# Status

## Accepted baseline

- Version `0.1.0-alpha.10-finance.1`, 306,320 bytes, SHA-256 `304a196aa8b8fd22af25bb5bd8ffdb47c902ba5298869e9ce06e3f5b0ea2e0c3`
  (`dist\alpha.10-finance.1\`). Rollback: `0.1.0-alpha.9-finance.1`, SHA-256 `3612965569cf0cd7dfc2c6c7e8380ff0d38762c14948305378c1b2156b0f70de`.
- Installed on NA and EU clients under `mods\2.4.2.1` (World of Tanks 2.4.2.1).
- Phase 13B reorganised the repository without functional change (structurally equivalent to the accepted package).
- Phase 14A (commit `7cb4c16`): the modern Gameface UI is implemented and previewed offline (Chromium, not Gameface). It was
  included in one isolated verification package built during Phase 13C (`0.1.0-alpha.11-finance.1`, SHA-256
  `5ee5a670b09023312a5b8ca7bf8831db57b00103aa80948e68bd99d16b27ff63`, in `E:\DK_TMP\SessionStats\verify-phase13c`). **That package
  is not an accepted candidate and was never installed or run in the game; the owner has not approved the UI visually.** The
  accepted package remains alpha.10, which predates the modern UI.
- Phase 13C (merged): the branch `refactor/13c-internal-packages` is kept:
  the Python package is split into `core`, `data`, `native`, `statistics`, `view` and `color_scale` with no functional change.
  Verified by 328 Python 2.7 tests, 328 Python 3 tests and the 85 harness tests, and by the isolated verification package
  above (33 entries, 27 modules imported from the archive, embedded colour defaults equal to the source JSON). Internal archive
  paths changed, so bytecode equivalence with alpha.10 is not claimed.
- Phase 14B (merged): the Gameface sources are organised into fragments under
  `src/gameface` and assembled by `tools/build_wotmod.py` into the unchanged runtime files. The assembled `hangar.js` and
  `widget.css` are byte-identical to the Phase 14A files (SHA-256 `a6ceae45…368f`, `fe1c20fc…a063`), the offline preview HTML is
  byte-identical and ten preview renders are pixel-identical. 343 tests per Python run and 85 harness tests pass. No
  package was built for release, nothing was installed and the game was not launched.

- Phase 14C (visually approved and pushed as `feature/14c-premium-ui`; not yet merged; integration awaits the final technical
  review): premium Gameface UI with 35 local PNG assets, a continuous win-rate ring, DK emblem, outline icons, segmented tabs, a
  distinct WN8 card, an expense distribution bar and the four views redesigned. Previewed offline only
  (`prototype/ui_preview_screens/14c/`, Chromium). The original reference images were restored (kept local under
  `prototype/modern_reference/`, untracked) and reviewed against the design. **Runtime validation is pending; no runtime
  candidate exists. Alpha.10 remains the accepted runtime baseline.**

- Reference artwork and comparison sheets are local-only and untracked (`.gitignore`). Four early comparison sheets
  (`cmp1.png` to `cmp4.png`) were published in commit `c91cbe3`; they were removed from tracking afterwards, but remain
  reachable through that historical commit (history was not rewritten).

## Validated

- Schema 2 partitioned storage, with a migration validated on NA; Schema 1 remains readable.
- Phase 12F (NA, 2026-12-02): one random battle (M3 Stuart, Steppes, victory) under alpha.10 on a second NA account.
  Native economics outcome `ok`, variant `premium_plus`. Stored gross 113631, ammunition 44000, repairs 352, consumables 0,
  reserve 11363, net not persisted; Finance derives 69279 (gross minus 44352 expenses). All values matched the native results
  screens. The battle was recorded once. The account store was created on that battle; the first account's 14 records were unchanged.
- Shutdown of the NA client was clean: SessionStats and DGI disposed with `errors=0`; both stores unchanged afterwards.
- Finance tab: native net count 0, derived net count 1, matched coverage 1/1.
- WN8 per battle matches the SessionStats expected-value table (2026-11-26).

## NOT TESTED

- Persistence after a restart with alpha.10 (the new battle surviving the next client start).
- EU runtime validation of alpha.10.
- Economic variants other than Premium PLUS in a live battle (Standard, Premium BASIC, WoT Plus flag).
- Live expense-mismatch behaviour (covered by unit tests only).

## Known limitations

- WNX is disabled pending a confirmed methodology (`CONFIRMED_WNX_POLICY = None`).
- `total_xp` is the avatar-record xp, not the final applied experience; manageable XP is not captured.
- Reserve credits semantics are provisional (a fixed ten-percent rule is not assumed).
- Arena `1753929000963530` (first account, before alpha.10) has gross and net null; it is not backfilled.
- SessionStats and SettingsLab WN8 differ slightly. Part is the expected-value table revision (SessionStats 2026-11-26, SettingsLab
  2026-11-30); about 2.7 points on the Phase 12F battle remain unexplained. Non-blocking.
- The WoT Plus "Premium" column in the native reports (Mines 39276 against a row sum of 42917) was not re-checked by the owner.
- The diagnostic ships disabled; it only arms with a local activation file.

## Next

Runtime validation of the approved Phase 14C UI (a candidate build, then entry import, UI mount and one recorded battle). Progression is not started.
The new Python package layout and the 14A UI have never run in the game: the first candidate built from them needs a runtime
check (entry import, UI mount, one recorded battle) before it can replace alpha.10.
Historical validation evidence: `E:\DK_Archive\SessionStats\evidence\` (see `docs/ARCHIVE_INDEX.md`).
