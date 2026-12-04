/* SessionStats Hangar widget and floating panel. Module entry follows the native loader contract.
 * ES5 renderer: Python is the only source of statistics; requests are single-flight per view. */
var runtimeURL = 'coui://gui/gameface/mods/dgi/dgi_runtime.js';
var cssURL = 'coui://gui/gameface/mods/driftkings_sessionstats/widget.css';
var marker = 'driftkings_sessionstats';
var columnSelector = '[class*="HangarScreen_userMissions_"]';
var neighborSelector = '.dk-moe, .dk-moe-card, .dk-moe-detail';
var MIN_WIDTH_UNITS = 205, HEIGHT_UNITS = 64, GAP_UNITS = 8, MARGIN_UNITS = 8;
// Phase 15C.8 adaptive panel. PANEL_UNITS x PANEL_HEIGHT_UNITS is the preferred (experimental) size; the Phase 14C size
// (PANEL_BASE_*) is the conservative fallback used when the carousel cannot be measured reliably. Everything is in logical
// units (the native scaled rem, see unitOf). CAROUSEL_CLEARANCE_UNITS is the positive gap kept above a measured carousel;
// FALLBACK_RESERVE_UNITS is the bottom strip reserved when it is not measured (the carousel top was 354 units above the
// viewport bottom at the native 2560x1440 capture). PANEL_ROOMY_UNITS is the width from which the larger text steps apply.
var PANEL_UNITS = 900, PANEL_MIN_UNITS = 420, PANEL_HEIGHT_UNITS = 600, PANEL_MIN_HEIGHT_UNITS = 240;
var PANEL_BASE_UNITS = 760, PANEL_BASE_HEIGHT_UNITS = 480, PANEL_ROOMY_UNITS = 840;
var CAROUSEL_CLEARANCE_UNITS = 12, FALLBACK_RESERVE_UNITS = 360;
var carouselSelector = '[data-test-id="vehicle-carousel"], [aria-label="Vehicle carousel"], [class*="Page_carousel_"]';
var carouselControlsSelector = '[class*="Page_carouselButtons_"], [class*="Page_filterTrigger_"]';
var RETRY_DELAY_MS = 250, RETRY_LIMIT = 20, REQUEST_TIMEOUT_MS = 4000, SEARCH_DELAY_MS = 300;
// Page sizes (rows per request). The backend accepts 1..50 rows and keeps every response under the 60 KiB budget, so the page
// size is a presentation choice. History rows are 36 units (roomy) or 42 units high in a content region of about 412 units in
// the preferred 900 x 600 panel, so 11 complete rows fit with a small clearance before the pager; taller pages stay reachable
// through the wheel scrolling of the content region. Vehicles and Finance keep the original 8 (Finance is a scrolling composite).
var PAGE = 8, HISTORY_PAGE = 11, DASH = '—';
var RETRYABLE = {anchor_missing: true, anchor_not_visible: true, invalid_bounds: true};
var PERIODS = [['current', 'Current Session'], ['6h', '6H'], ['24h', '24H'], ['7d', '7D']];
var AREAS = [['overview', 'Overview'], ['vehicles', 'Vehicles'], ['finance', 'Finance'], ['history', 'History']];
var CLASSES = [['lightTank', 'Light'], ['mediumTank', 'Medium'], ['heavyTank', 'Heavy'],
    ['AT-SPG', 'Tank Destroyer'], ['SPG', 'Artillery']];
var ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X'];
var COLUMNS = [['name', 'Vehicle'], ['tier', 'Tier'], ['battles', 'Battles'], ['win_rate', 'WR'],
    ['average_damage_dealt', 'Avg. damage'], ['damage_ratio', 'Dmg ratio'], ['wn8', 'WN8*'],
    ['wnx', 'WNX'], ['average_base_xp', 'Avg. base XP']];

// Phase 14C: icon names (each has a rule in styles/icons.css and a PNG in assets/), tick-ring size and class chips.
var ICON_NAMES = ['nav-overview', 'nav-overview-active', 'nav-vehicles', 'nav-vehicles-active', 'nav-history',
    'nav-history-active', 'nav-finance', 'nav-finance-active', 'stat-battles', 'stat-victory', 'stat-defeat',
    'stat-draw', 'stat-damage', 'stat-received', 'stat-ratio', 'stat-accuracy', 'stat-penetration', 'stat-frags',
    'stat-spotting', 'stat-assistance', 'stat-survival', 'stat-xp', 'stat-rating', 'fin-credits', 'fin-ammunition',
    'fin-repairs', 'fin-consumables', 'fin-expenses', 'fin-profit', 'fin-loss', 'fin-reserve', 'fin-coverage',
    'brand-emblem'];
var RING_TICKS = 100;
var CLASS_CHIPS = {lightTank: 'LT', mediumTank: 'MT', heavyTank: 'HT', 'AT-SPG': 'TD', SPG: 'SPG'};
