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

function finite(value) { return typeof value === 'number' && isFinite(value); }

// Same unit rule as the Marks on Gun card: the native scaled rem, with browser defaults reduced.
function unitOf(window) {
    var unit = parseFloat(window.getComputedStyle(window.document.documentElement).fontSize) || 1;
    if (unit >= 4) { unit /= 16; }
    return unit;
}

function shown(window, element) {
    var style = window.getComputedStyle(element);
    return style.display !== 'none' && style.visibility !== 'hidden' && !(parseFloat(style.opacity) < 0.05);
}

// Passive measurement only. The column is the layout anchor; its own opacity is not tested, but only
// members that are shown count towards the bottom edge (same rule as the Marks card).
function measure(window, doc) {
    var unit = unitOf(window), columns = doc.querySelectorAll(columnSelector);
    var m = {reason: null, matches: columns.length, visible: 0, unit: unit,
        minWidth: MIN_WIDTH_UNITS * unit, height: HEIGHT_UNITS * unit, gap: GAP_UNITS * unit,
        viewport: {width: window.innerWidth, height: window.innerHeight},
        bounds: null, left: 0, top: 0, width: 0};
    if (!columns.length) { m.reason = 'anchor_missing'; return m; }
    var column = columns[0], box = column.getBoundingClientRect();
    if (!finite(box.width) || !finite(box.height) || box.width <= 0) { m.reason = 'anchor_not_visible'; return m; }
    if (!finite(box.left) || !finite(box.right) || !finite(box.bottom)) { m.reason = 'invalid_bounds'; return m; }
    m.bounds = {left: box.left, right: box.right, top: box.top, bottom: box.bottom, width: box.width};
    var bottom = null, i, child, childBox;
    for (i = 0; i < column.children.length; i++) {
        child = column.children[i];
        childBox = child.getBoundingClientRect();
        if (childBox.height > 0 && shown(window, child)) {
            m.visible++;
            bottom = bottom === null ? childBox.bottom : Math.max(bottom, childBox.bottom);
        }
    }
    if (m.visible === 0) { m.reason = 'anchor_not_visible'; return m; }
    var neighbors = doc.querySelectorAll(neighborSelector);
    for (i = 0; i < neighbors.length; i++) {
        childBox = neighbors[i].getBoundingClientRect();
        if (childBox.height > 0 && shown(window, neighbors[i]) &&
                childBox.right > box.left && childBox.left < box.right) {
            bottom = Math.max(bottom, childBox.bottom);
        }
    }
    m.left = box.left; m.width = box.width; m.top = bottom + m.gap;
    if (box.width < m.minWidth) { m.reason = 'width_insufficient'; }
    else if (box.left < 0 || box.right > window.innerWidth) { m.reason = 'invalid_bounds'; }
    else if (m.top < 0 || m.top + m.height > window.innerHeight) { m.reason = 'height_insufficient'; }
    else { m.reason = 'placed'; }
    return m;
}

function formatNumber(value) {
    if (!finite(value)) { return DASH; }
    return String(Math.round(value)).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
}
function formatPercent(value) { return finite(value) ? value.toFixed(1) + '%' : DASH; }
function formatDecimal(value) { return finite(value) ? value.toFixed(2) : DASH; }
function ratingValue(rating) { var value = rating ? rating.value : null; return finite(value) ? value : null; }
function pad(number) { return number < 10 ? '0' + number : String(number); }
function formatTime(seconds) {
    if (!finite(seconds)) { return DASH; }
    var date = new Date(seconds * 1000);
    return pad(date.getDate()) + '.' + pad(date.getMonth() + 1) + '.' + date.getFullYear() + ' ' +
        pad(date.getHours()) + ':' + pad(date.getMinutes());
}
function resultLabel(result) {
    return result === 'victory' ? 'Victory' : result === 'defeat' ? 'Defeat' : result === 'draw' ? 'Draw' : (result || DASH);
}
function vehicleLabel(vehicle, id) { return vehicle && vehicle.name ? vehicle.name : 'Vehicle ' + id; }
function periodLabel(period) {
    for (var i = 0; i < PERIODS.length; i++) { if (PERIODS[i][0] === period) { return PERIODS[i][1]; } }
    return DASH;
}
function classLabel(value) {
    for (var i = 0; i < CLASSES.length; i++) { if (CLASSES[i][0] === value) { return CLASSES[i][1]; } }
    return 'All';
}
function percentOf(part, whole) { return whole ? (100 * part / whole).toFixed(2) + '%' : '0%'; }
function parse(text) {
    try { return JSON.parse(text); } catch (ignore) { return null; }
}
function panelShapeOk(area, value) {
    if (!value || typeof value !== 'object') { return false; }
    if (area === 'overview') { return !!value.summary && typeof value.summary === 'object'; }
    if (area === 'vehicle') { return !!value.summary && !!value.vehicle; }
    if (area === 'finance') {
        return !!value.summary && typeof value.summary === 'object' && !!value.page &&
            Object.prototype.toString.call(value.page.items) === '[object Array]';
    }
    return !!value.page && Object.prototype.toString.call(value.page.items) === '[object Array]';
}

function loadAsset(doc, tag, url, parent) {
    var node = doc.createElement(tag), finish;
    var ready = new Promise(function (resolve) {
        finish = function (ok) { node.onload = node.onerror = null; resolve(ok); };
        node.onload = function () { finish(true); };
        node.onerror = function () { finish(false); };
        if (tag === 'link') { node.rel = 'stylesheet'; node.href = url; }
        else { node.src = url; }
        parent.appendChild(node);
    });
    return {ready: ready, remove: function () {
        finish(false);
        if (node.parentNode) { node.parentNode.removeChild(node); }
    }};
}

function mount(window, source) {
    var doc = window.document;
    function add(parent, tag, className, text) {
        var node = doc.createElement(tag);
        if (className) { node.className = className; }
        if (text) { node.textContent = text; }
        parent.appendChild(node);
        return node;
    }
    function clear(node) { while (node.firstChild) { node.removeChild(node.firstChild); } }
    function button(parent, className, text, handler) {
        var node = add(parent, 'button', className, text);
        node.type = 'button';
        if (handler) { node.addEventListener('click', handler); }
        return node;
    }
    function log(message) {
        if (window.console && window.console.log) { window.console.log('[SessionStats] ' + message); }
    }

    // ---- Widget (card) -------------------------------------------------------------------------
    var root = add(doc.body, 'section', 'dss-widget');
    root.setAttribute('aria-label', 'SessionStats');
    root.setAttribute('aria-expanded', 'false');
    root.style.display = 'none';
    var icon = add(root, 'span', 'dss-icon');
    icon.setAttribute('aria-hidden', 'true');
    add(icon, 'i', 'dss-bar dss-bar-1');
    add(icon, 'i', 'dss-bar dss-bar-2');
    add(icon, 'i', 'dss-bar dss-bar-3');
    var main = add(root, 'div', 'dss-main');
    add(main, 'b', 'dss-title', 'SessionStats');
    add(main, 'small', 'dss-session', 'Current Session');
    var status = add(main, 'small', 'dss-status');
    status.setAttribute('aria-live', 'polite');
    var score = add(root, 'div', 'dss-score');
    var rating = add(score, 'strong', 'dss-rating');
    var ratingLabel = add(score, 'small', 'dss-rating-label', 'WN8*');
    var caret = add(root, 'span', 'dss-caret');
    caret.setAttribute('aria-hidden', 'true');
    var retry = button(root, 'dss-retry', 'Retry', retryCard);
    retry.style.display = 'none';

    // ---- Floating panel ------------------------------------------------------------------------
    var panel = add(doc.body, 'section', 'dss-panel');
    panel.setAttribute('aria-label', 'SessionStats statistics');
    panel.style.display = 'none';
    var head = add(panel, 'header', 'dss-head');
    var headText = add(head, 'div', 'dss-head-text');
    var mark = add(headText, 'span', 'dss-mark');
    mark.setAttribute('aria-hidden', 'true');
    add(mark, 'i', 'dss-mark-bar dss-mark-1');
    add(mark, 'i', 'dss-mark-bar dss-mark-2');
    add(mark, 'i', 'dss-mark-bar dss-mark-3');
    add(headText, 'b', 'dss-h1', 'SessionStats');
    var headPeriod = add(headText, 'small', 'dss-head-period', 'Current Session');
    var closeButton = button(head, 'dss-close', '×', onClose);
    closeButton.setAttribute('aria-label', 'Close SessionStats');
    var periodBar = add(panel, 'nav', 'dss-periods');
    var periodButtons = PERIODS.map(function (item) {
        return {period: item[0], node: button(periodBar, 'dss-period', item[1], function () { choosePeriod(item[0]); })};
    });
    var resetButton = button(periodBar, 'dss-reset', 'Reset current session', askReset);
    var confirm = add(panel, 'div', 'dss-confirm');
    confirm.style.display = 'none';
    add(confirm, 'span', 'dss-confirm-text', 'Reset Current Session? Battle history is preserved.');
    button(confirm, 'dss-confirm-cancel', 'Cancel', cancelReset);
    button(confirm, 'dss-confirm-go', 'Reset session', confirmReset);
    var areaBar = add(panel, 'nav', 'dss-areas');
    // Each tab carries a small glyph drawn with CSS boxes (no image and no font glyph). The button text stays the label.
    var areaButtons = AREAS.map(function (item) {
        var node = button(areaBar, 'dss-area', item[1], function () { chooseArea(item[0]); });
        var glyph = add(node, 'span', 'dss-glyph dss-glyph-' + item[0]);
        glyph.setAttribute('aria-hidden', 'true');
        add(glyph, 'i', 'dss-g1');
        add(glyph, 'i', 'dss-g2');
        add(glyph, 'i', 'dss-g3');
        return {area: item[0], node: node};
    });
    var toolbar = add(panel, 'div', 'dss-toolbar');
    toolbar.style.display = 'none';
    add(toolbar, 'span', 'dss-search-label', 'Search');
    var searchInput = add(toolbar, 'input', 'dss-search');
    searchInput.type = 'search';
    searchInput.setAttribute('placeholder', 'Search vehicle');
    searchInput.setAttribute('aria-label', 'Search vehicle');
    var tierButton = button(toolbar, 'dss-filter', '', cycleTier);
    var classButton = button(toolbar, 'dss-filter', '', cycleClass);
    var content = add(panel, 'div', 'dss-content');
    var pagerBar = add(panel, 'div', 'dss-pagerbar');
    var footer = add(panel, 'footer', 'dss-footer');
    var footerText = add(footer, 'small', 'dss-footer-text');

    // ---- State ---------------------------------------------------------------------------------
    var stopped = false, present = false, resId = null, ready = false, instance = null;
    var serial = 0, inflight = null, dirty = false, available = true, latest = -1;
    var layout = null, observer = null, sizeObserver = null, watchedColumn = null, watchedNeighbors = [];
    var retryTimer = null, retries = 0, lastReason = null, anchor = null;
    var panelOpen = false, area = 'overview', period = 'current', sort = 'battles', descending = true;
    var searchText = '', tier = null, vehicleClass = null, offset = 0, vehicleId = null;
    var panelResult = null, panelDirty = false, panelError = null, searchTimer = null;
    var resetDesire = null, resetNotice = null, confirming = false;
    var footerSummary = null, footerPeriod = null;
    var palette = null;   // colours from Python (results, unavailable, interface); null until first response

    function reportVisibility(reason, m) {
        root.setAttribute('data-dss-reason', reason);
        if (reason === lastReason) { return; }
        lastReason = reason;
        log('visibility=' + reason + ' instance=' + instance + ' anchors=' + m.matches +
            ' visibleMembers=' + m.visible + ' unit=' + m.unit + ' minWidth=' + m.minWidth +
            ' bounds=' + (m.bounds ? [m.bounds.left, m.bounds.width, m.bounds.top].join(',') : 'none') +
            ' top=' + m.top + ' height=' + m.height + ' viewport=' + m.viewport.width + 'x' + m.viewport.height);
    }
    function cancelRetry() {
        if (retryTimer !== null) { window.clearTimeout(retryTimer); retryTimer = null; }
    }
    // Bounded: the anchor may still be animating in. Observers keep re-measuring afterwards.
    function scheduleRetry() {
        if (stopped || retryTimer !== null || retries >= RETRY_LIMIT) { return; }
        retries++;
        retryTimer = window.setTimeout(function () { retryTimer = null; arrange(); }, RETRY_DELAY_MS);
    }
    function hide(reason) {
        root.style.display = 'none';
        anchor = null;
        reportVisibility(reason, {matches: 0, visible: 0, unit: unitOf(window), minWidth: 0,
            bounds: null, top: 0, height: 0, viewport: {width: window.innerWidth, height: window.innerHeight}});
        placePanel();
    }

    function placePanel() {
        if (!anchor || !panelOpen) { panel.style.display = 'none'; return; }
        var u = anchor.unit, room = anchor.left - (GAP_UNITS + MARGIN_UNITS) * u;
        var available = window.innerHeight - anchor.top - MARGIN_UNITS * u;
        if (room < PANEL_MIN_UNITS * u) {
            panel.style.display = 'none';
            panel.setAttribute('data-dss-panel', 'space_insufficient');
            return;
        }
        if (available < PANEL_MIN_HEIGHT_UNITS * u) {
            panel.style.display = 'none';
            panel.setAttribute('data-dss-panel', 'height_insufficient');
            return;
        }
        var width = Math.min(PANEL_UNITS * u, room), height = Math.min(PANEL_HEIGHT_UNITS * u, available);
        panel.setAttribute('data-dss-panel', 'open');
        panel.style.display = 'flex';
        panel.style.left = (anchor.left - GAP_UNITS * u - width) + 'px';
        panel.style.top = anchor.top + 'px';
        panel.style.width = width + 'px';
        panel.style.height = height + 'px';
    }

    function arrange() {
        layout = null;
        if (stopped) { return; }
        if (!present) { hide('view_absent'); return; }
        if (!available) { hide('account_unavailable'); return; }
        var column = doc.querySelector(columnSelector), neighbors, i;
        if (sizeObserver) {
            if (column !== watchedColumn) {
                if (watchedColumn) { sizeObserver.unobserve(watchedColumn); }
                watchedColumn = column;
                if (column) { sizeObserver.observe(column); }
            }
            neighbors = Array.prototype.slice.call(doc.querySelectorAll(neighborSelector));
            for (i = 0; i < watchedNeighbors.length; i++) {
                if (neighbors.indexOf(watchedNeighbors[i]) < 0) { sizeObserver.unobserve(watchedNeighbors[i]); }
            }
            for (i = 0; i < neighbors.length; i++) {
                if (watchedNeighbors.indexOf(neighbors[i]) < 0) { sizeObserver.observe(neighbors[i]); }
            }
            watchedNeighbors = neighbors;
        }
        var m = measure(window, doc);
        reportVisibility(m.reason, m);
        if (m.reason === 'placed') {
            cancelRetry();
            retries = 0;
            root.style.display = 'flex';
            root.style.left = m.left + 'px';
            root.style.top = m.top + 'px';
            root.style.width = m.width + 'px';
            root.style.fontSize = m.unit + 'px';
            anchor = {left: m.left, top: m.top, unit: m.unit};
            placePanel();
            return;
        }
        root.style.display = 'none';
        anchor = null;
        placePanel();
        if (RETRYABLE[m.reason]) { scheduleRetry(); } else { cancelRetry(); retries = 0; }
    }

    function scheduleLayout() {
        if (!stopped && layout === null) { layout = window.setTimeout(arrange, 0); }
    }

    function render(message, summary, failed) {
        var wn8 = summary && summary.wn8;
        var value = ratingValue(wn8);
        status.textContent = message;
        rating.textContent = value === null ? DASH : String(Math.round(value));
        ratingLabel.textContent = wn8 && wn8.total_battles > 0 && wn8.eligible_battles < wn8.total_battles && value !== null ?
            'WN8* ' + wn8.eligible_battles + '/' + wn8.total_battles : 'WN8*';
        ratingLabel.title = wn8 && value === null && summary.battles > 0 ? 'WN8 unavailable' : '';
        retry.style.display = failed ? 'block' : 'none';
        caret.style.display = failed ? 'none' : 'block';
        scheduleLayout();
    }

    // Paints a value with the classification Python produced. Unavailable values use the unavailable colour.
    // Only an explicit classification colour is applied. A value without one keeps the neutral text colour:
    // unavailable values arrive from Python already classified as unavailable.
    function paint(node, classification) {
        if (classification && classification.color) { node.style.color = classification.color; }
    }
    // Victory, draw and defeat keep a CSS fallback class, so the semantic colour survives a missing palette.
    function paintResult(node, result) {
        if (palette && palette.results && palette.results[result]) { node.style.color = palette.results[result]; }
    }
    function resultClass(result) {
        return result === 'victory' ? 'dss-good' : result === 'defeat' ? 'dss-bad' : result === 'draw' ? 'dss-draw' : '';
    }

    function finish(job) {
        inflight = null;
        if (job.timer !== null) { window.clearTimeout(job.timer); job.timer = null; }
    }
    function cancelInflight() { if (inflight) { finish(inflight); } }

    function onFailure(job, reason) {
        if (job.kind === 'card') {
            log('card rejected reason=' + reason);
            render('Data unavailable', null, true);
        } else if (job.kind === 'panel') {
            panelError = reason;
        } else if (resetDesire) {
            resetDesire.paused = true;
            resetNotice = reason;
        }
        renderPanel();
    }

    // Single-flight transport: one request in flight per view, the newest wanted query is sent next.
    function sendRequest(kind, key, operation, args, id, jobArea) {
        var job = {id: id, kind: kind, key: key, area: jobArea, timer: null};
        inflight = job;
        job.timer = window.setTimeout(function () {
            if (inflight === job) { finish(job); onFailure(job, 'request_timeout'); }
        }, REQUEST_TIMEOUT_MS);
        var payload = {request_id: id, instance_id: instance, operation: operation, args: args};
        if (!source.command('onRequest', {request: JSON.stringify(payload)})) {
            finish(job);
            onFailure(job, 'transport_unavailable');
            return;
        }
        if (inflight === job) { inspect(source.read()); }
    }

    function wantedQuery() {
        if (!panelOpen) { return null; }
        var base = {period: period}, operation = 'overview';
        if (area === 'vehicle') {
            operation = 'vehicle';
            base.vehicle_id = vehicleId;
        } else if (area === 'vehicles') {
            operation = 'vehicles';
            base.offset = offset; base.limit = PAGE; base.sort = sort; base.descending = descending;
            if (searchText) { base.search = searchText; }
            if (tier !== null) { base.tier = tier; }
            if (vehicleClass) { base.vehicle_class = vehicleClass; }
        } else if (area === 'history') {
            operation = 'history_page';
            base.offset = offset; base.limit = PAGE;
        } else if (area === 'finance') {
            operation = 'finance';
            base.offset = offset; base.limit = PAGE;
        }
        if (base.offset > 0 && !panelResult) { base.offset = 0; }
        var key = operation + ' ' + JSON.stringify(base);
        var args = {};
        Object.keys(base).forEach(function (name) { args[name] = base[name]; });
        if (args.offset > 0) { args.revision = panelResult.revision; }
        return {operation: operation, args: args, key: key, area: area};
    }

    function pump() {
        if (stopped || inflight || !instance || !available) { return; }
        if (resetDesire && !resetDesire.paused) {
            sendRequest('reset', 'reset', 'reset', {period: 'current', confirmed: true,
                request_id: resetDesire.id, revision: resetDesire.revision}, resetDesire.id, null);
            return;
        }
        var wanted = wantedQuery();
        if (wanted && (!panelResult || panelResult.key !== wanted.key || panelDirty)) {
            panelDirty = false;
            panelError = null;
            sendRequest('panel', wanted.key, wanted.operation, wanted.args, 'panel-' + (++serial), wanted.area);
            return;
        }
        if (dirty) {
            dirty = false;
            sendRequest('card', 'card', 'card', {period: 'current'}, 'card-' + (++serial), null);
        }
    }

    function retryCard(event) {
        if (event && event.stopPropagation) { event.stopPropagation(); }
        render('Loading…', null, false);
        dirty = true;
        pump();
    }

    function handleCard(value, err) {
        if (err === 'stale_revision') { dirty = true; log('card rejected reason=stale_revision'); return; }
        var summary = value && value.summary;
        if (err || !summary || typeof summary.battles !== 'number' || !value.session ||
                value.session.type !== 'current' || typeof value.revision !== 'string' ||
                typeof value.as_of !== 'number') {
            log('card rejected reason=' + (err || 'invalid_response'));
            if (!dirty) { render('Data unavailable', null, true); }
            return;
        }
        if (Number(value.revision) < latest) {
            // Superseded by a newer invalidation: request again instead of rendering it.
            log('card rejected reason=stale_revision');
            dirty = true;
            return;
        }
        if (dirty) { return; }
        latest = Number(value.revision);
        var count = summary.battles, rate = summary.win_rate;
        var text = count === 0 ? 'No battles this session' :
            count + (count === 1 ? ' battle' : ' battles') + ' · ' +
            (finite(rate) ? rate.toFixed(1) + '%' : DASH) + ' WR';
        log('card accepted revision=' + value.revision + ' battles=' + count);
        render(text, summary, false);
        paint(rating, summary.classes ? summary.classes.wn8 : null);
        log('rendered');
    }

    function handlePanel(job, value, err) {
        var wanted = wantedQuery();
        if (!wanted || job.key !== wanted.key) { return; }   // superseded by navigation: discard
        if (err === 'stale_revision') {
            log('panel rejected reason=stale_revision');
            if (offset > 0) { offset = 0; }
            panelResult = null;
            panelDirty = true;
            return;
        }
        if (err) { panelError = err; return; }
        var revision = value && value.revision;
        if (typeof revision !== 'string' || typeof value.as_of !== 'number' || !panelShapeOk(job.area, value)) {
            panelError = 'invalid_response';
            return;
        }
        if (Number(revision) < latest) { panelDirty = true; return; }
        latest = Math.max(latest, Number(revision));
        panelResult = {key: job.key, value: value, revision: revision};
        panelDirty = false;
        panelError = null;
        if (job.area === 'overview') { footerSummary = value.summary; footerPeriod = period; }
    }

    function handleReset(value, err) {
        if (!resetDesire) { return; }
        if (err === 'stale_revision') {
            resetDesire = null;
            resetNotice = 'stale';
            dirty = true;
            panelDirty = true;
            return;
        }
        if (err) { resetDesire = null; resetNotice = err; return; }
        var revision = value && value.revision;
        if (typeof revision !== 'string' || !value.session) {
            resetDesire = null;
            resetNotice = 'invalid_response';
            return;
        }
        resetDesire = null;
        confirming = false;
        resetNotice = 'done';
        latest = Math.max(latest, Number(revision));
        dirty = true;
        panelDirty = true;
        log('reset accepted revision=' + revision);
    }

    function handleResponse(job, data) {
        var value = data.value, err = null;
        if (value && typeof value === 'object' && value.colors) { palette = value.colors; }
        if (!data.ok) { err = 'request_failed'; }
        else if (value && (value.ok === false || value.error)) { err = value.error || 'request_failed'; }
        if (err === 'account_unavailable') {
            available = false; dirty = false; panelResult = null; resetDesire = null; confirming = false;
            render('Loading…', null, false);
            hide('account_unavailable');
            return;
        }
        if (job.kind === 'card') { handleCard(value, err); }
        else if (job.kind === 'panel') { handlePanel(job, value, err); }
        else { handleReset(value, err); }
        renderPanel();
    }

    function inspect(snapshot) {
        if (stopped) { return; }
        if (!snapshot.present || resId !== snapshot.resId) {
            cancelInflight();
            ready = false; instance = null; latest = -1; available = true; dirty = false;
            panelResult = null; panelDirty = false; panelError = null; resetDesire = null; resetNotice = null;
            confirming = false; offset = 0;
            resId = snapshot.resId;
            if (!snapshot.present) { present = false; hide('view_absent'); return; }
        }
        present = true;
        if (!ready) {
            ready = true;
            if (!source.command('onReady')) { ready = false; return; }
            snapshot = source.read();
        }
        var ack = parse(snapshot.ack);
        if (!ack || ack.v !== 1 || ack.ack !== 'onReady' || ack.component !== marker ||
                typeof ack.instance_id !== 'string') { return; }
        if (instance !== ack.instance_id) {
            cancelInflight();
            instance = ack.instance_id; latest = -1; available = true; dirty = true;
            panelResult = null; panelDirty = false;
            log('mounted instance=' + instance);
            render('Loading…', null, false);
        }

        var envelope = parse(snapshot.payload), data = envelope && envelope.data;
        if (envelope && envelope.v === 1 && data && data.instance_id === instance) {
            if (envelope.type === 'sessionstats.invalidate' && Number(data.revision) > latest) {
                latest = Number(data.revision);
                available = data.account_available === true;
                dirty = available;
                panelDirty = available;
                if (!available) {
                    cancelInflight();
                    panelResult = null; resetDesire = null; confirming = false;
                    render('Loading…', null, false);
                    hide('account_unavailable');
                    renderPanel();
                    return;
                }
            } else if (envelope.type === 'hangar.response' && inflight && data.request_id === inflight.id) {
                var job = inflight;
                finish(job);
                handleResponse(job, data);
            }
        }
        pump();
    }

    // ---- Panel actions -------------------------------------------------------------------------
    function onWidgetClick() {
        if (stopped) { return; }
        panelOpen = !panelOpen;
        if (!panelOpen) { confirming = false; }
        renderPanel();
        pump();
    }
    function onClose() {
        if (stopped) { return; }
        panelOpen = false;
        confirming = false;
        renderPanel();
    }
    function choosePeriod(value) {
        if (stopped) { return; }
        period = value; offset = 0;
        renderPanel(); pump();
    }
    function chooseArea(value) {
        if (stopped) { return; }
        area = value; offset = 0;
        renderPanel(); pump();
    }
    function chooseSort(column) {
        if (stopped) { return; }
        if (sort === column) { descending = !descending; }
        else { sort = column; descending = column !== 'name'; }
        offset = 0;
        renderPanel(); pump();
    }
    function openVehicle(id) {
        if (stopped) { return; }
        area = 'vehicle'; vehicleId = id; offset = 0;
        renderPanel(); pump();
    }
    function goOffset(value) {
        if (stopped) { return; }
        offset = value;
        renderPanel(); pump();
    }
    function onSearchInput() {
        if (searchTimer !== null) { window.clearTimeout(searchTimer); }
        searchTimer = window.setTimeout(function () {
            searchTimer = null;
            var text = searchInput.value ? String(searchInput.value).trim() : '';
            if (text === searchText || stopped) { return; }
            searchText = text; offset = 0;
            renderPanel(); pump();
        }, SEARCH_DELAY_MS);
    }
    function cycleTier() {
        if (stopped) { return; }
        tier = tier === null ? 1 : (tier >= 10 ? null : tier + 1);
        offset = 0;
        renderPanel(); pump();
    }
    function cycleClass() {
        if (stopped) { return; }
        var index = -1, i;
        for (i = 0; i < CLASSES.length; i++) { if (CLASSES[i][0] === vehicleClass) { index = i; } }
        vehicleClass = index + 1 < CLASSES.length ? CLASSES[index + 1][0] : null;
        offset = 0;
        renderPanel(); pump();
    }
    function askReset() {
        if (stopped) { return; }
        if (latest < 0) { resetNotice = 'not_ready'; } else { confirming = true; resetNotice = null; }
        renderPanel();
    }
    function cancelReset() {
        if (stopped) { return; }
        confirming = false;
        renderPanel();
    }
    function confirmReset() {
        if (stopped || latest < 0 || resetDesire) { return; }
        resetDesire = {id: 'reset-' + (++serial) + '-' + Math.floor(Math.random() * 1000000),
            revision: String(latest), paused: false};
        confirming = false;
        resetNotice = 'sending';
        renderPanel(); pump();
    }
    function retryReset() {
        if (stopped || !resetDesire) { return; }
        resetDesire.paused = false;
        resetNotice = 'sending';
        renderPanel(); pump();
    }
    function retryPanel() {
        if (stopped) { return; }
        panelError = null;
        renderPanel(); pump();
    }

    // ---- Rendering -----------------------------------------------------------------------------
    // Shared column definitions (rem). A header and its data rows use the same definitions, so the
    // columns line up without an HTML table: each row is a single-line flex row of fixed-width cells.
    var VEHICLE_COLUMNS = [
        {key: 'name', label: 'Vehicle', width: 160, align: 'left'},
        {key: 'tier', label: 'Tier', width: 40, align: 'center'},
        {key: 'battles', label: 'Battles', width: 72, align: 'right'},
        {key: 'win_rate', label: 'WR', width: 56, align: 'right'},
        {key: 'average_damage_dealt', label: 'Avg. damage', width: 88, align: 'right'},
        {key: 'damage_ratio', label: 'Dmg ratio', width: 76, align: 'right'},
        {key: 'wn8', label: 'WN8*', width: 64, align: 'right'},
        {key: 'wnx', label: 'WNX', width: 56, align: 'right'},
        {key: 'average_base_xp', label: 'Avg. base XP', width: 88, align: 'right'}
    ];
    var HISTORY_COLUMNS = [
        {key: 'time', label: 'Time', width: 120, align: 'left'},
        {key: 'vehicle', label: 'Vehicle', width: 124, align: 'left'},
        {key: 'map', label: 'Map', width: 84, align: 'left'},
        {key: 'result', label: 'Result', width: 60, align: 'left'},
        {key: 'damage', label: 'Damage', width: 64, align: 'right'},
        {key: 'assist', label: 'Assist', width: 56, align: 'right'},
        {key: 'frags', label: 'Frags', width: 48, align: 'right'},
        {key: 'base_xp', label: 'Base XP', width: 64, align: 'right'},
        {key: 'wn8', label: 'WN8*', width: 56, align: 'right'},
        {key: 'wnx', label: 'WNX', width: 52, align: 'right'}
    ];

    function note(parent, text) { return add(parent, 'p', 'dss-note', text); }
    function emptyNote(parent, text) { return add(parent, 'p', 'dss-note dss-empty', text); }
    function sectionTitle(parent, text) { return add(parent, 'p', 'dss-section-title', text); }
    // A thin share bar. Only drawn for a real percentage; an unavailable value never gets a bar.
    function meter(parent, percent) {
        if (!finite(percent)) { return null; }
        var track = add(parent, 'span', 'dss-meter'), fill = add(track, 'span', 'dss-meter-fill');
        fill.style.width = Math.max(0, Math.min(100, percent)).toFixed(1) + '%';
        return track;
    }
    function cell(row, column, text, className) {
        var node = add(row, 'span', 'dss-cell dss-' + column.align + (className ? ' ' + className : ''), text);
        node.style.width = column.width + 'rem';
        return node;
    }
    function headerRow(parent, columns, sortable) {
        var row = add(parent, 'div', 'dss-row dss-row-head');
        columns.forEach(function (column) {
            var node = add(row, 'span', 'dss-cell dss-' + column.align);
            node.style.width = column.width + 'rem';
            if (sortable) {
                var label = column.label + (sort === column.key ? (descending ? ' v' : ' ^') : '');
                button(node, 'dss-sort', label, function () { chooseSort(column.key); });
            } else {
                node.textContent = column.label;
            }
        });
        return row;
    }
    // One group of statistics: label above value, four equal cards in one flex row. An optional fifth entry is a
    // percentage drawn as a thin bar under the value.
    function statRow(parent, entries, headline) {
        var row = add(parent, 'div', headline ? 'dss-row dss-stats dss-headline' : 'dss-row dss-stats');
        entries.forEach(function (item) {
            var stat = add(row, 'div', 'dss-stat');
            add(stat, 'span', 'dss-label', item[0]);
            paint(add(stat, 'span', 'dss-value', item[1]), item[3]);
            if (item[4] !== undefined) { meter(stat, item[4]); }
            if (item[2]) { stat.title = item[2]; }
        });
        return row;
    }
    // Damage dealt against damage received as one proportional bar. Drawn only when both totals are known.
    function compareBar(parent, dealt, received) {
        if (!finite(dealt) || !finite(received) || dealt + received <= 0) { return null; }
        var track = add(parent, 'div', 'dss-compare');
        track.setAttribute('aria-label', 'Damage dealt against damage received');
        var first = add(track, 'span', 'dss-compare-dealt'), second = add(track, 'span', 'dss-compare-received');
        first.style.width = (100 * dealt / (dealt + received)).toFixed(1) + '%';
        second.style.width = (100 * received / (dealt + received)).toFixed(1) + '%';
        return track;
    }
    function overviewBody(parent, s) {
        var wn8 = s.wn8 || {}, wnx = s.wnx || {}, classes = s.classes || {};
        if (s.battles === 0) { emptyNote(parent, 'No battles in this period.'); }
        var wn8Value = ratingValue(wn8), wnxValue = ratingValue(wnx);
        statRow(parent, [
            ['Battles', formatNumber(s.battles)],
            ['Win rate', formatPercent(s.win_rate), '', classes.win_rate, s.win_rate],
            ['WN8*', formatNumber(wn8Value), wn8Value === null && s.battles > 0 ? 'WN8 unavailable' : '', classes.wn8],
            ['WNX', formatNumber(wnxValue), wnxValue === null ? 'WNX unavailable' : '', classes.wnx]
        ], true);
        var legend = add(parent, 'div', 'dss-row dss-legend');
        paintResult(add(legend, 'span', resultClass('victory'), formatNumber(s.victories) + ' Victories'), 'victory');
        paintResult(add(legend, 'span', resultClass('draw'), formatNumber(s.draws) + ' Draws'), 'draw');
        paintResult(add(legend, 'span', resultClass('defeat'), formatNumber(s.defeats) + ' Defeats'), 'defeat');
        var bar = add(parent, 'div', 'dss-bar-track');
        [[s.victories, 'dss-seg-win', 'victory'], [s.draws, 'dss-seg-draw', 'draw'], [s.defeats, 'dss-seg-loss', 'defeat']].forEach(function (seg) {
            var part = add(bar, 'span', seg[1]);
            part.style.width = percentOf(seg[0], s.battles);
            if (palette && palette.results && palette.results[seg[2]]) { part.style.background = palette.results[seg[2]]; }
        });
        sectionTitle(parent, 'Damage');
        statRow(parent, [
            ['Total damage dealt', formatNumber(s.damage_dealt)],
            ['Total damage received', formatNumber(s.damage_received)],
            ['Average damage', formatNumber(s.average_damage_dealt)],
            ['Damage ratio', formatDecimal(s.damage_ratio), '', classes.damage_ratio]
        ]);
        compareBar(parent, s.damage_dealt, s.damage_received);
        sectionTitle(parent, 'Support and frags');
        statRow(parent, [
            ['Assistance', formatNumber(s.assistance_total)],
            ['Combined damage', formatNumber(s.combined_damage)],
            ['Frags', formatNumber(s.kills)],
            ['Average frags', formatDecimal(s.average_kills)]
        ]);
        sectionTitle(parent, 'Detection and survival');
        statRow(parent, [
            ['Detected', formatNumber(s.spotted)],
            ['Average detected', formatDecimal(s.average_spotted)],
            ['Survival rate', formatPercent(s.survival_rate), '', null, s.survival_rate],
            ['Kill/death', formatDecimal(s.kill_death_ratio), '', classes.kill_death_ratio]
        ]);
        sectionTitle(parent, 'Accuracy and experience');
        statRow(parent, [
            ['Hit rate', formatPercent(s.hit_rate), '', null, s.hit_rate],
            ['Penetration rate', formatPercent(s.penetration_rate), '', null, s.penetration_rate],
            ['Base XP', formatNumber(s.base_xp)],
            ['Average base XP', formatNumber(s.average_base_xp)]
        ]);
    }
    function vehicleClassLabel(vehicle) { return vehicle && vehicle.class ? classLabel(vehicle.class) : DASH; }
    function tierText(value) { return finite(value) && value >= 1 && value <= 10 ? ROMAN[value - 1] : DASH; }
    function pager(parent, page, noun) {
        var bar = add(parent, 'div', 'dss-pager');
        button(bar, page.offset > 0 ? 'dss-page' : 'dss-page dss-off', 'Previous', function () {
            if (page.offset > 0) { goOffset(Math.max(0, page.offset - PAGE)); }
        });
        var pages = Math.max(1, Math.ceil(page.total / PAGE)), current = Math.floor(page.offset / PAGE) + 1;
        add(bar, 'span', 'dss-page-info', 'Page ' + current + ' of ' + pages + ' · ' +
            formatNumber(page.total) + ' ' + noun);
        var hasNext = page.next_offset !== null && page.next_offset !== undefined;
        button(bar, hasNext ? 'dss-page' : 'dss-page dss-off', 'Next', function () {
            if (hasNext) { goOffset(page.next_offset); }
        });
        return bar;
    }
    function vehiclesBody(parent, page) {
        if (page.total === 0) {
            note(parent, searchText || tier !== null || vehicleClass ?
                'No vehicles match the search or filter.' : 'No vehicles in this period.');
            return;
        }
        var list = add(parent, 'div', 'dss-list');
        list.setAttribute('aria-label', 'Vehicle statistics');
        headerRow(list, VEHICLE_COLUMNS, true);
        page.items.forEach(function (item, index) {
            var v = item.vehicle || {}, s = item.summary || {}, id = v.vehicle_id, classes = s.classes || {};
            var row = add(list, 'div', 'dss-row dss-row-body' + (index % 2 ? ' dss-row-alt' : ''));
            row.addEventListener('click', function () { openVehicle(id); });
            var nameCell = cell(row, VEHICLE_COLUMNS[0], '', 'dss-name');
            var nameButton = button(nameCell, 'dss-vehicle', vehicleLabel(v, id), function (event) {
                if (event && event.stopPropagation) { event.stopPropagation(); }
                openVehicle(id);
            });
            nameButton.title = vehicleLabel(v, id);   // long names are clipped in the row; the full name stays reachable
            if (!v.name) { add(nameCell, 'span', 'dss-muted', ' metadata unavailable'); }
            cell(row, VEHICLE_COLUMNS[1], tierText(v.tier), 'dss-gold');
            cell(row, VEHICLE_COLUMNS[2], formatNumber(s.battles));
            paint(cell(row, VEHICLE_COLUMNS[3], formatPercent(s.win_rate)), classes.win_rate);
            cell(row, VEHICLE_COLUMNS[4], formatNumber(s.average_damage_dealt));
            paint(cell(row, VEHICLE_COLUMNS[5], formatDecimal(s.damage_ratio)), classes.damage_ratio);
            paint(cell(row, VEHICLE_COLUMNS[6], formatNumber(ratingValue(s.wn8))), classes.wn8);
            paint(cell(row, VEHICLE_COLUMNS[7], formatNumber(ratingValue(s.wnx))), classes.wnx);
            cell(row, VEHICLE_COLUMNS[8], formatNumber(s.average_base_xp));
        });
        pager(pagerBar, page, 'vehicles');
    }
    function vehicleBody(parent, value) {
        var v = value.vehicle || {}, s = value.summary || {};
        var header = add(parent, 'div', 'dss-row dss-subhead');
        add(header, 'span', 'dss-h2', vehicleLabel(v, vehicleId));
        button(header, 'dss-back', 'Back to vehicles', function () {
            if (stopped) { return; }
            area = 'vehicles'; vehicleId = null; offset = 0;
            renderPanel(); pump();
        });
        if (!v.name) { note(parent, 'Vehicle metadata unavailable.'); }
        add(parent, 'p', 'dss-muted', tierText(v.tier) + ' · ' + vehicleClassLabel(v) + ' · ' +
            (v.nation || DASH));
        if (s.battles === 0) { note(parent, 'No battles for this vehicle in this period.'); }
        overviewBody(parent, s);
    }
    function historyBody(parent, page) {
        if (page.total === 0) { note(parent, 'No battles in this period.'); return; }
        var list = add(parent, 'div', 'dss-list');
        list.setAttribute('aria-label', 'Battle history');
        headerRow(list, HISTORY_COLUMNS, false);
        page.items.forEach(function (item, index) {
            var v = item.vehicle || {};
            var known = item.result === 'victory' || item.result === 'defeat' || item.result === 'draw';
            var row = add(list, 'div', 'dss-row dss-row-body' + (index % 2 ? ' dss-row-alt' : '') +
                (known ? ' dss-res-' + item.result : ''));
            cell(row, HISTORY_COLUMNS[0], formatTime(item.battle_started_at));
            cell(row, HISTORY_COLUMNS[1], vehicleLabel(v, item.vehicle_id)).title = vehicleLabel(v, item.vehicle_id);
            cell(row, HISTORY_COLUMNS[2], item.map_name || DASH);
            paintResult(cell(row, HISTORY_COLUMNS[3], resultLabel(item.result),
                (resultClass(item.result) + ' dss-pill').trim()), item.result);
            cell(row, HISTORY_COLUMNS[4], formatNumber(item.damage_dealt));
            cell(row, HISTORY_COLUMNS[5], formatNumber(item.assistance_total));
            cell(row, HISTORY_COLUMNS[6], formatNumber(item.kills));
            cell(row, HISTORY_COLUMNS[7], formatNumber(item.base_xp));
            paint(cell(row, HISTORY_COLUMNS[8], formatNumber(ratingValue(item.wn8))), item.classes ? item.classes.wn8 : null);
            paint(cell(row, HISTORY_COLUMNS[9], formatNumber(ratingValue(item.wnx))), item.classes ? item.classes.wnx : null);
        });
        pager(pagerBar, page, 'battles');
    }

    // ---- Finance (Phase 10D). Values come from the bounded finance operation only. Null is unknown and shown as a
    // dash in the unavailable colour; a numeric zero is shown as zero. Bars are scaled to the largest verified
    // expense, never to a share of the total, so no percentage is derived from incomplete coverage.
    var FINANCE_VEHICLE_COLUMNS = [
        {key: 'name', label: 'Vehicle', width: 170, align: 'left'},
        {key: 'battles', label: 'Battles', width: 64, align: 'right'},
        {key: 'gross', label: 'Gross', width: 88, align: 'right'},
        {key: 'expenses', label: 'Expenses', width: 88, align: 'right'},
        {key: 'net', label: 'Net', width: 88, align: 'right'},
        {key: 'matched', label: 'Matched', width: 72, align: 'right'}
    ];
    var FINANCE_BATTLE_COLUMNS = [
        {key: 'time', label: 'Time', width: 120, align: 'left'},
        {key: 'vehicle', label: 'Vehicle', width: 128, align: 'left'},
        {key: 'gross', label: 'Gross', width: 72, align: 'right'},
        {key: 'expenses', label: 'Expenses', width: 80, align: 'right'},
        {key: 'net', label: 'Net', width: 80, align: 'right'},
        {key: 'reserve', label: 'Reserve', width: 72, align: 'right'},
        {key: 'source', label: 'Source', width: 64, align: 'left'},
        {key: 'status', label: 'Reconciliation', width: 104, align: 'left'}
    ];
    var RECONCILIATION_LABELS = {match: 'Match', mismatch: 'Mismatch', native_only: 'Native only',
        derived_only: 'Derived only', unavailable: 'Unavailable'};
    var EXPENSE_ROWS = [['ammunition', 'Ammunition'], ['repair', 'Repairs'], ['consumables', 'Consumables']];

    // Income and profit use the positive colour; expenses and losses use the negative colour; zero and
    // informational values stay neutral; unknown values use the unavailable colour.
    function financeTone(node, value, kind) {
        var colors = palette && palette.interface ? palette.interface : {};
        if (!finite(value)) {
            node.className = (node.className + ' dss-muted').trim();
            if (palette && palette.unavailable) { node.style.color = palette.unavailable; }
            return;
        }
        if (value === 0 || kind === 'neutral') { return; }
        // Expenses are costs: a positive expense is shown negative. Income, profit and loss follow their sign.
        var negative = kind === 'cost' ? value > 0 : value < 0;
        if (negative) {
            if (colors.negative) { node.style.color = colors.negative; } else { node.className += ' dss-bad'; }
        } else if (colors.positive) { node.style.color = colors.positive; } else { node.className += ' dss-good'; }
    }
    function creditText(value) {
        if (!finite(value)) { return DASH; }
        var rounded = Math.round(value);
        return (rounded < 0 ? '-' : '') + formatNumber(Math.abs(rounded));
    }
    function ofText(count, total) { return finite(count) ? formatNumber(count) + ' of ' + formatNumber(total) : DASH; }
    function financeHeadline(parent, s) {
        var matched = s.matched || {}, gross = s.gross || {}, net = s.net || {}, reserve = s.reserve || {};
        var row = add(parent, 'div', 'dss-row dss-stats dss-headline');
        var values = [
            ['Gross income', creditText(gross.value), 'Gross on ' + ofText(gross.eligible_battles, s.battles) + ' battles', 'income', gross.value],
            ['Expenses (matched)', creditText(matched.total_expenses), 'Matched battles: ' + ofText(matched.battles, s.battles), 'cost', matched.total_expenses],
            ['Net profit or loss', creditText(net.value), 'Net on ' + ofText(net.eligible_battles, s.battles) + ' battles', 'signed', net.value],
            ['Average net', creditText(s.average_net), 'Average over battles with a net value', 'signed', s.average_net]
        ];
        values.forEach(function (item) {
            // The net card carries a green or red top accent only when its value is a real non-zero credit amount.
            var tone = item[3] === 'signed' && finite(item[4]) && item[4] !== 0 ?
                (item[4] > 0 ? ' dss-stat-net-up' : ' dss-stat-net-down') : '';
            var stat = add(row, 'div', 'dss-stat' + tone);
            add(stat, 'span', 'dss-label', item[0]);
            var node = add(stat, 'span', 'dss-value', item[1]);
            financeTone(node, item[4], item[3]);
            stat.title = item[2];
        });
        return row;
    }
    function financeCounts(parent, s) {
        var net = s.net || {}, reserve = s.reserve || {}, row = add(parent, 'div', 'dss-row dss-stats');
        var hasNet = finite(net.eligible_battles) && net.eligible_battles > 0;
        var counts = [
            ['Profitable', hasNet ? formatNumber(s.profitable_battles) : DASH, 'Battles with a positive net', 'income', hasNet ? s.profitable_battles : null],
            ['Loss-making', hasNet ? formatNumber(s.loss_battles) : DASH, 'Battles with a negative net', 'cost', hasNet ? s.loss_battles : null],
            ['Break-even', hasNet ? formatNumber(s.break_even_battles) : DASH, 'Battles with zero net', 'neutral', hasNet ? s.break_even_battles : null],
            ['Reserve (not in net)', creditText(reserve.value), 'Informational reserve credits; never subtracted from net', 'neutral', reserve.value]
        ];
        counts.forEach(function (item, index) {
            // The reserve card is visually separate: it is informational and never part of net.
            var stat = add(row, 'div', index === 3 ? 'dss-stat dss-stat-reserve' : 'dss-stat');
            add(stat, 'span', 'dss-label', item[0]);
            var node = add(stat, 'span', 'dss-value', item[1]);
            financeTone(node, item[4], item[3]);
            stat.title = item[2];
        });
        return row;
    }
    function financeCoverage(parent, s) {
        var total = s.battles, matched = s.matched || {}, gross = s.gross || {}, net = s.net || {};
        sectionTitle(parent, 'Coverage');
        if (finite(total) && total > 0 && finite(matched.battles)) {
            var line = add(parent, 'div', 'dss-coverage');
            add(line, 'span', 'dss-coverage-text', 'Matched ' + ofText(matched.battles, total));
            var track = add(line, 'span', 'dss-coverage-track'), fill = add(track, 'span', 'dss-coverage-fill');
            fill.style.width = Math.max(0, Math.min(100, 100 * matched.battles / total)).toFixed(1) + '%';
        }
        note(parent, 'Coverage: gross ' + ofText(gross.eligible_battles, total) + ' battles · net ' +
            ofText(net.eligible_battles, total) + ' · matched ' + ofText(matched.battles, total) +
            ' (gross, expenses and net on the same battles)');
        if (total > 0 && (matched.battles || 0) < total) {
            note(parent, 'Partial coverage: independent totals cover different battles and are not a reconciled statement.');
        }
        if (!(net.eligible_battles > 0)) {
            note(parent, total > 0 ? 'No eligible net values: no profit or loss conclusion.' : 'No battles in this period.');
        }
        var sources = s.net_source || {};
        if ((sources.native || 0) + (sources.derived || 0) > 0) {
            note(parent, 'Net source: native ' + formatNumber(sources.native || 0) + ' · derived ' +
                formatNumber(sources.derived || 0));
        }
    }
    function financeExpenses(parent, s) {
        var expenses = s.expenses || {}, largest = 0, i;
        for (i = 0; i < EXPENSE_ROWS.length; i++) {
            var metric = expenses[EXPENSE_ROWS[i][0]] || {};
            if (finite(metric.value) && metric.value > largest) { largest = metric.value; }
        }
        sectionTitle(parent, 'Expense breakdown');
        add(parent, 'p', 'dss-muted', 'Verified expenses only; bars are scaled to the largest.');
        EXPENSE_ROWS.forEach(function (item) {
            var metric = expenses[item[0]] || {}, row = add(parent, 'div', 'dss-row dss-expense');
            add(row, 'span', 'dss-expense-label', item[1]);
            var value = add(row, 'span', 'dss-expense-value', creditText(metric.value));
            financeTone(value, metric.value, 'cost');
            var track = add(row, 'span', 'dss-fin-track');
            var fill = add(track, 'span', 'dss-fin-fill');
            if (palette && palette.interface && palette.interface.negative) { fill.style.background = palette.interface.negative; }
            if (finite(metric.value) && largest > 0) { fill.style.width = (100 * metric.value / largest).toFixed(1) + '%'; }
            else { fill.style.width = '0%'; }
            add(row, 'span', 'dss-muted', ofText(metric.eligible_battles, s.battles));
        });
    }
    function financeVehicles(parent, vehicles, s) {
        var items = vehicles.items || [], total = finite(vehicles.total) ? vehicles.total : items.length;
        sectionTitle(parent, 'Vehicle profitability');
        add(parent, 'p', 'dss-muted', 'Matched totals per vehicle.');
        if (items.length === 0) { note(parent, 'No vehicles in this period.'); return; }
        var list = add(parent, 'div', 'dss-list');
        list.setAttribute('aria-label', 'Vehicle profitability');
        headerRow(list, FINANCE_VEHICLE_COLUMNS, false);
        items.forEach(function (item) {
            var v = item.vehicle || {}, sum = item.summary || {}, id = v.vehicle_id;
            var matched = sum.matched || {}, row = add(list, 'div', 'dss-row dss-row-body');
            row.addEventListener('click', function () { openVehicle(id); });
            var nameCell = cell(row, FINANCE_VEHICLE_COLUMNS[0], '', 'dss-name');
            button(nameCell, 'dss-vehicle', vehicleLabel(v, id), function (event) {
                if (event && event.stopPropagation) { event.stopPropagation(); }
                openVehicle(id);
            });
            cell(row, FINANCE_VEHICLE_COLUMNS[1], formatNumber(sum.battles));
            financeTone(cell(row, FINANCE_VEHICLE_COLUMNS[2], creditText(sum.gross ? sum.gross.value : null)),
                sum.gross ? sum.gross.value : null, 'income');
            financeTone(cell(row, FINANCE_VEHICLE_COLUMNS[3], creditText(matched.total_expenses)),
                matched.total_expenses, 'cost');
            financeTone(cell(row, FINANCE_VEHICLE_COLUMNS[4], creditText(sum.net ? sum.net.value : null)),
                sum.net ? sum.net.value : null, 'signed');
            cell(row, FINANCE_VEHICLE_COLUMNS[5], ofText(matched.battles, sum.battles));
        });
        if (total > items.length) {
            note(parent, 'Showing ' + formatNumber(items.length) + ' of ' + formatNumber(total) +
                ' vehicles (most battles first). Other vehicles are not listed here.');
        }
    }
    function financeBattles(parent, page, names) {
        sectionTitle(parent, 'Battle details');
        if (page.total === 0) { note(parent, 'No battles in this period.'); return; }
        var list = add(parent, 'div', 'dss-list');
        list.setAttribute('aria-label', 'Battle financial details');
        headerRow(list, FINANCE_BATTLE_COLUMNS, false);
        page.items.forEach(function (item) {
            var row = add(list, 'div', 'dss-row dss-row-body');
            var net = item.effective_net;
            cell(row, FINANCE_BATTLE_COLUMNS[0], formatTime(item.battle_started_at));
            cell(row, FINANCE_BATTLE_COLUMNS[1], names[item.vehicle_id] || ('Vehicle ' + item.vehicle_id));
            financeTone(cell(row, FINANCE_BATTLE_COLUMNS[2], creditText(item.gross)), item.gross, 'income');
            financeTone(cell(row, FINANCE_BATTLE_COLUMNS[3], creditText(item.total_expenses)), item.total_expenses, 'cost');
            financeTone(cell(row, FINANCE_BATTLE_COLUMNS[4], creditText(net)), net, 'signed');
            financeTone(cell(row, FINANCE_BATTLE_COLUMNS[5], creditText(item.reserve)), item.reserve, 'neutral');
            cell(row, FINANCE_BATTLE_COLUMNS[6], item.net_source || DASH);
            var status = RECONCILIATION_LABELS[item.reconciliation] || DASH;
            var statusNode = cell(row, FINANCE_BATTLE_COLUMNS[7], status);
            if (item.reconciliation === 'mismatch' && palette && palette.interface && palette.interface.negative) {
                statusNode.style.color = palette.interface.negative;   // both values kept; the disagreement is shown
            } else if (item.reconciliation === 'mismatch') {
                statusNode.className += ' dss-bad';
            }
        });
        pager(pagerBar, page, 'battles');
    }
    function financeBody(parent, value) {
        var s = value.summary || {}, vehicles = value.vehicles || {}, names = {};
        (vehicles.items || []).forEach(function (item) {
            if (item.vehicle && item.vehicle.vehicle_id) { names[item.vehicle.vehicle_id] = vehicleLabel(item.vehicle, item.vehicle.vehicle_id); }
        });
        if (!s.battles) { emptyNote(parent, 'No battles in this period.'); }
        financeHeadline(parent, s);
        financeCounts(parent, s);
        financeCoverage(parent, s);
        financeExpenses(parent, s);
        financeVehicles(parent, vehicles, s);
        financeBattles(parent, value.page || {total: 0, items: []}, names);
    }

    function notice(text, label, handler) {
        var row = add(content, 'div', 'dss-notice');
        add(row, 'span', '', text);
        if (label) { button(row, 'dss-retry-action', label, handler); }
    }

    function buildContent(wanted) {
        if (resetNotice) {
            if (resetNotice === 'timeout' || resetNotice === 'request_timeout') {
                notice('Reset not confirmed.', 'Retry reset', retryReset);
            } else if (resetNotice === 'done') {
                note(content, 'Current Session reset. Refreshing.');
            } else if (resetNotice === 'stale') {
                note(content, 'Data changed before the reset. Confirm again.');
            } else if (resetNotice === 'sending') {
                note(content, 'Resetting Current Session…');
            } else if (resetNotice === 'not_ready') {
                note(content, 'Statistics are not loaded yet.');
            }
        }
        if (panelError) { notice('Request failed (' + panelError + ').', 'Retry', retryPanel); return; }
        if (!wanted) { return; }
        if (!panelResult || panelResult.key !== wanted.key) { note(content, 'Loading…'); return; }
        var value = panelResult.value;
        if (area === 'overview') { overviewBody(content, value.summary); }
        else if (area === 'vehicles') { vehiclesBody(content, value.page); }
        else if (area === 'vehicle') { vehicleBody(content, value); }
        else if (area === 'finance') { financeBody(content, value); }
        else { historyBody(content, value.page); }
    }

    // The single rating coverage indicator: WN8 coverage of the latest overview, and WNX availability.
    function footerLine() {
        if (!footerSummary || footerPeriod !== period) { return 'WNX unavailable'; }
        var wn8 = footerSummary.wn8 || {};
        return 'Rating coverage: WN8* ' + formatNumber(wn8.eligible_battles) + '/' + formatNumber(wn8.total_battles) +
            ' battles \u00b7 ' + (ratingValue(footerSummary.wnx) === null ? 'WNX unavailable' : 'WNX');
    }

    function renderPanel() {
        if (stopped) { return; }
        var wanted = panelOpen ? wantedQuery() : null;
        root.className = panelOpen ? 'dss-widget dss-open' : 'dss-widget';
        root.setAttribute('aria-expanded', panelOpen ? 'true' : 'false');
        headPeriod.textContent = periodLabel(period);
        periodButtons.forEach(function (item) {
            item.node.className = 'dss-period' + (item.period === period ? ' dss-pressed' : '');
        });
        areaButtons.forEach(function (item) {
            var active = item.area === area || (item.area === 'vehicles' && area === 'vehicle');
            item.node.className = 'dss-area' + (active ? ' dss-pressed' : '');
        });
        resetButton.className = 'dss-reset' + (latest < 0 || resetDesire ? ' dss-off' : '');
        confirm.style.display = confirming ? 'flex' : 'none';
        toolbar.style.display = area === 'vehicles' ? 'flex' : 'none';
        tierButton.textContent = 'Tier: ' + (tier === null ? 'All' : ROMAN[tier - 1]);
        classButton.textContent = 'Class: ' + classLabel(vehicleClass);
        footerText.textContent = footerLine();
        clear(content);
        clear(pagerBar);
        if (panelOpen) { buildContent(wanted); }
        pagerBar.style.display = pagerBar.firstChild ? 'flex' : 'none';   // no empty band on views without paging
        placePanel();
    }

    // ---- Widget wiring and lifecycle -----------------------------------------------------------
    function dispose() {
        if (stopped) { return; }
        stopped = true;
        cancelInflight();
        cancelRetry();
        if (searchTimer !== null) { window.clearTimeout(searchTimer); searchTimer = null; }
        if (layout !== null) { window.clearTimeout(layout); layout = null; }
        if (observer) { observer.disconnect(); }
        if (sizeObserver) { sizeObserver.disconnect(); }
        retry.removeEventListener('click', retryCard);
        root.removeEventListener('click', onWidgetClick);
        window.removeEventListener('resize', scheduleLayout);
        doc.removeEventListener('transitionend', scheduleLayout, true);
        source.dispose();
        if (root.parentNode) { root.parentNode.removeChild(root); }
        if (panel.parentNode) { panel.parentNode.removeChild(panel); }
        log('disposed');
    }

    try {
        render('Loading…', null, false);
        root.addEventListener('click', onWidgetClick);
        window.addEventListener('resize', scheduleLayout);
        doc.addEventListener('transitionend', scheduleLayout, true);
        searchInput.addEventListener('input', onSearchInput);
        if (window.ResizeObserver) { sizeObserver = new window.ResizeObserver(scheduleLayout); }
        if (window.MutationObserver) {
            observer = new window.MutationObserver(function (changes) {
                for (var i = 0; i < changes.length; i++) {
                    if (!root.contains(changes[i].target) && !panel.contains(changes[i].target)) { scheduleLayout(); return; }
                }
            });
            observer.observe(doc.body, {subtree: true, childList: true, attributes: true,
                attributeFilter: ['style', 'class', 'hidden']});
        }
        log('mount observers resize=' + (sizeObserver ? 'yes' : 'no') + ' mutation=' + (observer ? 'yes' : 'no'));
        source.watch(inspect);
    } catch (error) { dispose(); throw error; }
    return dispose;
}

function Empty() { return null; }

export default {
    plugin: async function () {
        var stopped = false, dispose = null, script = null, css = null;
        return {
            init: async function () {
                var doc = window.document;
                try {
                    if (!window.DGI || !window.DGI.engineModel) {
                        script = loadAsset(doc, 'script', runtimeURL, doc.head);
                        var loaded = await script.ready;
                        script.remove();
                        if (!loaded || stopped || !window.DGI || !window.DGI.engineModel) { return Empty; }
                    }
                    css = loadAsset(doc, 'link', cssURL, doc.head);
                    if (await css.ready && !stopped) {
                        dispose = mount(window, window.DGI.engineModel.createModelSource(window,
                            {mode: 'subview', marker: marker}));
                    }
                } catch (error) {
                    if (css) { css.remove(); }
                    if (window.console && window.console.warn) { window.console.warn('[SessionStats] widget unavailable'); }
                }
                return Empty;
            },
            destroy: async function () {
                stopped = true;
                if (dispose) { dispose(); dispose = null; }
                if (script) { script.remove(); }
                if (css) { css.remove(); }
            }
        };
    }
};
