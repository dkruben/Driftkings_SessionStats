/* SessionStats Hangar widget and floating panel. Module entry follows the native loader contract.
 * ES5 renderer: Python is the only source of statistics; requests are single-flight per view. */
var runtimeURL = 'coui://gui/gameface/mods/dgi/dgi_runtime.js';
var cssURL = 'coui://gui/gameface/mods/driftkings_sessionstats/widget.css';
var marker = 'driftkings_sessionstats';
var columnSelector = '[class*="HangarScreen_userMissions_"]';
var neighborSelector = '.dk-moe, .dk-moe-card, .dk-moe-detail';
var MIN_WIDTH_UNITS = 205, HEIGHT_UNITS = 64, GAP_UNITS = 8, MARGIN_UNITS = 8;
var PANEL_UNITS = 760, PANEL_MIN_UNITS = 420, PANEL_HEIGHT_UNITS = 480, PANEL_MIN_HEIGHT_UNITS = 240;
var RETRY_DELAY_MS = 250, RETRY_LIMIT = 20, REQUEST_TIMEOUT_MS = 4000, SEARCH_DELAY_MS = 300;
var PAGE = 8, DASH = '—';
var RETRYABLE = {anchor_missing: true, anchor_not_visible: true, invalid_bounds: true};
var PERIODS = [['current', 'Current Session'], ['6h', '6H'], ['24h', '24H'], ['7d', '7D']];
var AREAS = [['overview', 'Overview'], ['vehicles', 'Vehicles'], ['history', 'History'], ['finance', 'Finance']];
var CLASSES = [['lightTank', 'Light'], ['mediumTank', 'Medium'], ['heavyTank', 'Heavy'],
    ['AT-SPG', 'Tank Destroyer'], ['SPG', 'Artillery']];
var ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X'];
var COLUMNS = [['name', 'Vehicle'], ['tier', 'Tier'], ['battles', 'Battles'], ['win_rate', 'WR'],
    ['average_damage_dealt', 'Avg. damage'], ['damage_ratio', 'Dmg ratio'], ['wn8', 'WN8*'],
    ['wnx', 'WNX'], ['average_base_xp', 'Avg. base XP']];

