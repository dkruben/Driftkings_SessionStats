# Status

## Accepted candidate (Phase 18.10, 2026-12-04): DSS 0.1.0-alpha.13-wnx.2 + DGI poc.16 (WNX implemented)

- Accepted as the internal functional candidate on the NA client 2.4.2.1; not a public release, not a WGMods submission or approval. Package `net.driftkings.sessionstats.wotmod` 0.1.0-alpha.13-wnx.2: 494,977 B, 68 entries, SHA-256 `63c92b5378adbce769c37e330cdb875b5578f0573122b896d1cdb8aebaa4df5e`; DGI poc.16 is unchanged.
- Native validation (owner-confirmed): Tests A, A.2, B, C and D (Phase 18.5 to 18.7) and the seven final wnx.2 checks (colours in Overview, Vehicles and History, WN8 colours, empty periods, a Random battle with statistics update, normal shutdown). Independent technical evidence is in the archived Phase 18.7 and 18.10 reports; it covers requests, lifecycle, storage and numeric WNX; colours are verified by replaying the provider, not by screenshots.
- Frozen: the WNX formula and rounding, the `radio_track` assistance policy, the nine-band WNX colour scale (equal to SettingsLab 0.1.10, classified at the displayed whole number; booleans and strings unavailable), WN8, and the accepted UI.
- Open conditions: Tomato.gg dataset terms and the assistance definition are unresolved. The WNX expected-value dataset is local-test-only: never committed, bundled or redistributed (WNX stays unavailable without a locally supplied dataset). A native battle with positive stun assistance is not verified (covered by automated tests). Public distribution and WGMods are separate decisions.

## Previous accepted baseline (Phase 17.9, 2026-12-04): DSS 0.1.0-alpha.12-ui.8 + DGI poc.16

- Accepted as the **internal functional baseline for continued development**, replacing alpha.10-finance.1. It is not a public release, not a WGMods submission or approval, and not a claim of exhaustive multi-realm compatibility.
- DSS `net.driftkings.sessionstats.wotmod` 0.1.0-alpha.12-ui.8: 492,980 B, SHA-256 `164616a03b375beab36043043ce3278cd5d394177eb3cae2af7724e4c765e514`, 68 entries (installed on NA 2.4.2.1). DGI `net.driftkings.gameface_poc.wotmod` poc.16: 213,941 B, SHA-256 `7adf08081f8d776842488c96b0aa7f5a2aad30a14cccfcecabe0c624e5a136ed`, byte-identical since Phase 17.2.
- Automated results (archived runs): Python 2.7 353 tests OK; Python 3 353 tests OK (2 skipped, as before); Node harness 127/127; Gameface assembly verification passed. Synthetic tests do not establish native rendering.
- Native NA validation (owner-confirmed; no independent visual verification is claimed): ui.7 passed seven checks (History pagination of 11, scrolling, Finance, panel operation); ui.8 passed ten smoke checks (panel open, Vehicles tab, T-28 and BT-5 search, clearing, tab switching, repeated open/close, search after reopening, normal close and shutdown, game.log preservation). Independent log review of the ui.8 session (04:04:43-04:06:45): 22 requests all published, no tracebacks or JS exceptions, no resource failures, listener unsubscribed, DGI `errors=0`, `live=0`, collector disposed, monitor `Normal exit`, storage unchanged.
- Phase 17 scope completed: Gameface compatibility fixes, native Warhelios font, premium visual refinements, adaptive placement, vehicle portrait resolver, readability refinements, native wheel direction, History pagination (11 per page), search listener disposal, DGI capability consolidation (3 local commits), DSS consolidation commit.
- Known limitations (documented, not blockers): deferred native portrait filename capitalisation (`a118_m4_thunderbolt_CN`); generic fallback for vehicles without supported native portraits; minor cosmetic alignment differences; incomplete legacy DGI test suites that need missing helpers; the historical hang root cause remains undetermined; native acceptance limited to NA; fixed History pagination of 11 battles per page; existing native Gameface limitations.
- Phase 18 readiness: next development phase is WNX (not started). Preserve the validated WN8 calculations, statistical contracts, collector behaviour, persistence and account isolation, financial calculations and coverage, and the native Gameface presentation. Progression, personalization and further visual work remain future work.
- Rollback packages and evidence are preserved in E:\DK_Archive\SessionStats\rollback and E:\DK_Archive\SessionStats\evidence (ui.3 to ui.7 and alpha.10-finance.1).

## Previous accepted baseline (superseded in Phase 17.9)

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

## Alpha.12 candidate (Phase 16A, awaiting native validation)

- Version `0.1.0-alpha.12-ui.1`, 483,859 bytes, 68 entries, SHA-256 `0b47af35cb3dd0fd200ed693377783711a212616a24cb84b3d08f454a53f7ed9`
  (`dist\alpha.12-ui.1\`, built with CPython 2.7.18 and verified: inventory exact, ZIP CRC ok, 27 modules imported from the archive).
  Packaged `hangar.js` (SHA-256 `2f3d3006…8626`, 96,820 bytes) and `widget.css` (`143f79ce…db4f7b`, 42,145 bytes) equal the assembled sources.
- **Source provenance:** base commit `c8fe8e7f026ef602db8cd4503547a42b9080a111` plus an uncommitted working tree (Phases 15C.4 to 15C.8 and
  the Phase 15D CSS correction). The candidate is not that commit. Digest of the 130 LF-normalised files under `src`, `tools` and `tests`
  (including untracked ones): `cb20f7f82b7039085e89f0de33dfabf5a24b95e7c052b30e3ca19531c0637a31`; the per-file manifest is in
  `E:\DK_Archive\SessionStats\candidates\phase16a\source_manifest_sha256.txt`.
- Installed on the NA client only (`D:\Games\World_of_Tanks_NA\mods\2.4.2.1`, client v.2.4.2.1 #1012) on 2026-12-03. The game was not launched by
  the installation. **Native validation is pending; alpha.10 remains the accepted runtime baseline.**
- Changes versus alpha.11: adaptive 900 x 600 panel with carousel clearance, SVG win-rate ring, native vehicle and statistic artwork
  resolved from the installed client, one optional `icon` field in vehicle metadata, roomy text steps and a size correction that keeps the
  ring percentage inside its ring. Collector, storage, statistics, finance and WNX policy are unchanged; no new requests.
- Alpha.11 (`0.1.0-alpha.11-ui.1`, 454,468 bytes, SHA-256 `8008d8895b96beba89c4a461d82aca5cb74aa9b5707bf9c1af4fc457c4207ab4`,
  `dist\alpha.11-ui.1\`) was installed on NA in Phase 15B. It was never accepted as a baseline and the owner's validation result is not
  recorded here. It was the installed package until alpha.12 replaced it.
- Rollback copies outside the game: `E:\DK_Archive\SessionStats\rollback\phase16a-preinstall\` (alpha.11 as installed, and alpha.10).
- Phase 15D (integrated review): 352 Python 2.7 tests, 352 Python 3 tests (2 justified skips: the throwaway package builds need
  Python 2.7) and 119 harness tests passed. The three Phase 15C.3 probe files were archived to
  `E:\DK_Archive\SessionStats\research\phase15c3-probes\` (`prototype\mod_driftkings_sessionstats_probe15c3.py`,
  `prototype\native_visual_probe.js`, `tests\test_native_visual_probe.js`, with `SHA256SUMS.txt`).

## Candidate 0.1.0-alpha.13-wnx.1 / wnx.2 (Phases 18.2 and 18.8; wnx.2 ACCEPTED in Phase 18.10, see the top of this file)

- WNX production policy `SELECTED_WNX_POLICY = radio_track` (`assistance_spotting` + `assistance_tracking`; stun, smoke and inspire excluded). Basis: owner authorization supported by Wargaming API and native assistance semantics and the unicum.gg reference (commit 477615fe, AGPL-3.0, technical reference only). Publisher (Tomato.gg) clarification pending; this is not a publisher-confirmed definition.
- Formula, coefficients and rounding unchanged from the Phase 18.1 verification (Tomato.gg Implementation source): single battle/vehicle rounds before the 1.65 factor, session/period aggregates round after it; aggregates are one weighted calculation, never an average of battle ratings.
- Dataset: locally supplied only, never bundled or committed; no automatic download. `tools\import_wnx_dataset.py` imports a local file through the validated cache (raw and table SHA-256, formula and policy identity, fallback count, local-snapshot revision label). Without a compatible dataset WNX stays unavailable (`ratings.wnx` status `missing`, `invalid` or `incompatible`).
- Colour classes for WNX (Phase 18.8, candidate `0.1.0-alpha.13-wnx.2`, built, not installed): WNX uses its own nine-band `wnx_9` scale equal to the released Driftkings SettingsLab 0.1.10 palette (source commit `ca150d17`): 0/200/400/800/1200/1600/1800/2200/2800 lower bounds, a valid value below 0 takes the first band, no upper limit, unavailable WNX `#CCCCCC`. DSS stays independent of SettingsLab (the reference is a pinned copy inside `tests/test_wnx_colours.py`). WN8 keeps `rating_10` untouched; the classification precision stays the displayed whole number.

## Candidate 0.1.0-alpha.12-ui.8 (ACCEPTED as the internal functional baseline in Phase 17.9; see the top of this file)

- `build\0.1.0-alpha.12-ui.8\net.driftkings.sessionstats.wotmod`: 492,980 B, SHA-256 `164616a03b375beab36043043ce3278cd5d394177eb3cae2af7724e4c765e514`, 68 entries, ZIP CRC ok. Differs from ui.7 only in `meta.xml`, `hangar.js` (101,393 B, `b705beb0...`) and the `colors_default.pyc` timestamp (code identical).
- Change: `core/lifecycle.js` dispose() removes the `input` listener that mount registers on the search input. Every other widget-owned listener and both observers were already symmetric.

## Candidate 0.1.0-alpha.12-ui.7 (installed in Phase 17.7; owner-confirmed natively; superseded by ui.8)

- `build\0.1.0-alpha.12-ui.7\net.driftkings.sessionstats.wotmod`: 492,915 B, SHA-256 `f17a185b4de1a6db5c485531fda882461975ed6491bcf553432945f8a3ef04f5`, 68 entries. Differs from ui.6 only in `meta.xml`, `hangar.js` (101,328 B, `3469ae1e...`) and the `colors_default.pyc` timestamp.
- Change: the History view requests and pages 11 battles per page (`HISTORY_PAGE` in `core/constants.js`, used by `core/requests.js` and the pager in `components/lists.js`) instead of the shared 8; 11 rows of 36 rem fit the roomy 900x600 content region (about 412 rem), 12 would overflow. Vehicles and Finance keep 8. Backend limit (1..50) and the 60 KiB payload budget unchanged.
- Rollback copies: ui.6 in E:\DK_Archive\SessionStats\rollback\phase17_7-preinstall, ui.7 in E:\DK_Archive\SessionStats\rollback\phase17_8-preinstall.

## Candidate 0.1.0-alpha.12-ui.6 (installed in Phase 17.6; replaced by ui.7 in Phase 17.7; native session 03:34-03:40 clean; wheel acceptance by the owner pending; NOT promoted)

- `build\0.1.0-alpha.12-ui.6\net.driftkings.sessionstats.wotmod`: 492,327 B, SHA-256 `fc726287ba5f7a6cbaa2cc2954842226a006fe49616d2ccdfe33c142d81c99a3`, 68 entries, ZIP CRC ok. Differs from ui.5 only in `meta.xml`, `hangar.js` (100,740 B, `3a423ff2...`) and the `colors_default.pyc` timestamp (code identical); `widget.css` and every Python code object are unchanged.
- Defect (owner, ui.5): wheel up scrolled the panel down and vice versa. DSS had no wheel handler and relied on native `overflow-y: auto`. Fix (`core/interaction.js`, `core/lifecycle.js`): one `wheel` listener on `.dss-content`, using the SettingsLab convention (positive `deltaY` or `wheelDelta` = wheel-up; `scrollTop` decreases for up, increases for down), fixed 60-unit step, clamped, only consumed when it moves; removed on dispose. Native behaviour of the correction is NOT yet validated.
- State summary: ui.5 = previously installed, natively validated apart from the wheel; ui.6 = installed, synthetic tests only; rollback copy of ui.5 in `E:\DK_Archive\SessionStats\rollback\phase17_6-preinstall\`; accepted functional baseline = alpha.10-finance.1 until the owner promotes a candidate. Known limitations: deferred portrait `a118_m4_thunderbolt_CN` capitalisation, vehicles without native portraits, minor cosmetic alignment differences, incomplete legacy DGI tests, undetermined historical hang cause, NA-only native validation.

## Candidate 0.1.0-alpha.12-ui.5 (installed Phase 17.5; native session of 2026-12-04 03:11-03:15 clean and visually accepted except the inverted mouse wheel; replaced by ui.6 in Phase 17.6; NOT promoted)

- `build\0.1.0-alpha.12-ui.5\net.driftkings.sessionstats.wotmod`: 490,675 B, SHA-256 `e13b7b834e602c4044a0f9d977513439e82175cbb9b9ef12c5315b52f6a62367`, 68 entries, ZIP CRC ok. Differs from ui.4 only in `meta.xml`, `hangar.js` (99,088 B, `046ac308...`), `widget.css` (46,693 B, `0e1127be...`) and the `colors_default.pyc` timestamp (code identical); all other 64 entries and all Python code objects are identical, so statistics, economics, collector and persistence are unchanged. Source manifest digest `be5930da...` (LF-normalised, 129 files) in `E:\DK_Archive\SessionStats\candidates\phase17_4\`.
- Contents: generic portrait resolver (dash/underscore spellings, Phase 17.3); readable colour lift for the Vehicles-list and detail win-rate text; smaller win-rate label (14rem) on the tick ring of the vehicle detail. Known and deferred: portrait `a118_m4_thunderbolt_CN.png` (case-preserving file name; native `R` keys keep case, so the lower-cased descriptor cannot match without enumerating the resource table, which is unverified natively).
- State summary: ui.4 = functionally validated, previously installed (Phases 17.2-17.4); ui.5 = built, synthetically verified and INSTALLED (Phase 17.5; rollback copy of ui.4 in `E:\DK_Archive\SessionStats\rollback\phase17_5-preinstall\`), native acceptance pending; accepted functional baseline = alpha.10-finance.1 until the owner promotes a candidate. Synthetic tests do not establish native rendering.

## Candidate 0.1.0-alpha.12-ui.4 (installed Phase 17.2 until replaced by ui.5 in Phase 17.5; functionally validated in Phase 17.3 (runtime, storage, owner visual checklist); NOT promoted)

- Installed on NA since Phase 17.2: ui.4 (byte-identical to the build below), replacing ui.3 (487,537 B, `91c166ba...`; rollback copy in `E:\DK_Archive\SessionStats\rollback\phase17_2-preinstall\`), with DGI poc.16 unchanged. ui.4 has no native validation yet; do not read it as accepted. Phase 17 functional validation of ui.3 (one Random Battle, accepted once; economics, persistence, account isolation, normal exits) is recorded in `E:\DK_Archive\SessionStats\investigations\phase17\`; the accepted functional baseline stays alpha.10-finance.1 until the owner promotes a candidate.
- `build\0.1.0-alpha.12-ui.4\net.driftkings.sessionstats.wotmod`: 489,616 B, SHA-256 `b2686c744bfb6b7e533ca2860cd34bd30eb20b5b8b149888b4323ccc697a2c74`, 68 entries; only `meta.xml`, `hangar.js`, `widget.css` and the `colors_default.pyc` timestamp differ from ui.3. Refinements: ring label, History date/time, Finance value/coverage, detail portrait scale (see CHANGELOG). Synthetic tests only (Python 2.7/3: 352 each, Node harness 122); native rendering unverified.

## Candidate 0.1.0-alpha.12-ui.3 (Phases 16H.2-16H.6; INSTALLED on NA 2.4.2.1 on 2026-12-04, awaiting Phase 17 native validation; not promoted)

- Phase 16H.6: the exact verified package below replaced ui.2 in `mods\2.4.2.1` of the NA client (rollback copy of ui.2 in `E:\DK_Archive\SessionStats\rollback\phase16h6-preinstall\`). The game has not been launched since; nothing is validated natively.

- The working tree (uncommitted) has Gameface compatibility corrections (unsupported `inline-block`, `max-width: none`, dashed borders; WN8 chip sizing) and native Warhelios font reuse (no `@font-face`, no `styles/base.css`); they are in ui.3, not in ui.2.
- `build\0.1.0-alpha.12-ui.3\net.driftkings.sessionstats.wotmod` (487,537 B, SHA-256 `91c166ba70cd81d75002c2a36ffc7c06f8201d3a7a3c77a779bc42a8bd8b58cc`, 68 entries) was built and verified with `--compare-sources`; a copy is archived outside the repository. This is the package now installed on NA; nothing was published to `dist`. Native rendering of Warhelios and of the other changes is unverified. Tests: Python 2.7 and 3 suites (352 each) and the Node harness (120) pass; they are synthetic.

## Alpha.12 final visual candidate (Phase 16C, awaiting native validation)

- Version `0.1.0-alpha.12-ui.2`, 488,072 bytes, 68 entries, SHA-256 `44409db248cbebc24fd8a1ed899b3f3531acd727f04d634a6e63d9cef8ed6f71`
  (`dist\alpha.12-ui.2\`, CPython 2.7.18, verified: inventory exact, ZIP CRC ok, 27 modules imported). `hangar.js` `9eff366f…6b4a`
  (96,902 bytes) and `widget.css` `e56a0b57…3dfd` (46,276 bytes) equal the assembled sources. It supersedes `0.1.0-alpha.12-ui.1`
  (SHA-256 `0b47af35…ed9`, kept in `dist\alpha.12-ui.1\`), which is the pre-install backup in
  `E:\DK_Archive\SessionStats\rollback\phase16c-preinstall\`.
- Differences from alpha.12-ui.1: the Phase 16B visual refinement (CSS and five History class hooks) plus two corrections found in
  the owner's native screenshots: the win-rate text is 15 units (the "100.0%" text, 64 px at 19 units, exceeded the 58 px ring
  interior) and History rows are 36 units with a 2 unit gap between the date and the time (the gap was 0). Python modules are
  byte-identical except the generated `colors_default.pyc` (build-directory path and timestamp only; the embedded defaults are verified equal).
- **Source provenance:** base commit `c8fe8e7f026ef602db8cd4503547a42b9080a111` plus an uncommitted working tree. Digest of the 130
  LF-normalised files under `src`, `tools` and `tests`: `cc7b53f47f09614eccc45dbc578116137d82e56df2cb46de364719914fa02158`
  (manifest in `E:\DK_Archive\SessionStats\candidates\phase16c\source_manifest_sha256.txt`).
- Installed on NA only on 2026-12-03. The ring and History corrections are verified only in Chromium; the native font width and
  the detail portrait remain to be confirmed in the client. **Alpha.10 remains the accepted runtime baseline.**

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

- WNX (Phase 18.2, candidate alpha.13-wnx.1) is unavailable until a compatible locally supplied expected-value table is imported; the radio+tracking policy is owner-authorized and evidence-supported but not confirmed by the Tomato.gg publisher.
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
