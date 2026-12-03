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

