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
    var cardIcon = add(root, 'span', 'dss-icon');
    cardIcon.setAttribute('aria-hidden', 'true');
    add(cardIcon, 'i', 'dss-bar dss-bar-1');
    add(cardIcon, 'i', 'dss-bar dss-bar-2');
    add(cardIcon, 'i', 'dss-bar dss-bar-3');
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
    var head = add(panel, 'header', 'dss-head dss-banner');
    var headText = add(head, 'div', 'dss-head-text');
    icon(headText, 'brand-emblem', 'dss-mark');   // the Driftkings DK slash mark, a local PNG
    var brand = add(headText, 'div', 'dss-brandmark');
    add(brand, 'b', 'dss-brand', 'DRIFTKINGS');
    add(brand, 'small', 'dss-brand-mods', 'MODS');
    var titles = add(headText, 'div', 'dss-titles');
    add(titles, 'b', 'dss-h1', 'SessionStats');
    var headRight = add(head, 'div', 'dss-head-right');
    // The chip states the scope, not a live feed: it shows only for the current session (data since the last reset).
    var stateChip = add(headRight, 'small', 'dss-state', 'Current');
    stateChip.title = 'Statistics since the last session reset. The panel loads them when opened; it does not stream.';
    var closeButton = button(headRight, 'dss-close', '×', onClose);
    closeButton.setAttribute('aria-label', 'Close SessionStats');
    var periodBar = add(panel, 'nav', 'dss-periods');
    var periodButtons = PERIODS.map(function (item) {
        return {period: item[0], node: button(periodBar, 'dss-period', item[1], function () { choosePeriod(item[0]); })};
    });
    var periodSummary = add(periodBar, 'span', 'dss-period-summary');
    var resetButton = button(periodBar, 'dss-reset', 'Reset current session', askReset);
    var confirm = add(panel, 'div', 'dss-confirm');
    confirm.style.display = 'none';
    add(confirm, 'span', 'dss-confirm-text', 'Reset Current Session? Battle history is preserved.');
    button(confirm, 'dss-confirm-cancel', 'Cancel', cancelReset);
    button(confirm, 'dss-confirm-go', 'Reset session', confirmReset);
    var areaBar = add(panel, 'nav', 'dss-areas');
    // Each tab carries a navigation icon (a local PNG; the active tab swaps to the orange variant). The button text stays the label.
    var areaButtons = AREAS.map(function (item) {
        var node = button(areaBar, 'dss-area', item[1], function () { chooseArea(item[0]); });
        var glyph = icon(node, 'nav-' + item[0], 'dss-glyph dss-glyph-' + item[0]);   // CSS order puts it left of the label
        return {area: item[0], node: node, glyph: glyph};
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
    var watchedCarousel = null, widthExtra = 0, rebuilding = false, lastGeometry = null;   // adaptive panel (Phase 15C.8)
    var palette = null;   // colours from Python (results, unavailable, interface); null until first response

