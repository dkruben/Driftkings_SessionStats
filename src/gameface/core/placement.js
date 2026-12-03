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

    // Places the panel from the measured rectangles (see panelGeometry in layout.js). A change of the usable width also changes
    // the list column widths and the text steps, so the content is rebuilt once when the density class changes.
    function placePanel() {
        if (!anchor || !panelOpen) { panel.style.display = 'none'; return; }
        var u = anchor.unit;
        var g = panelGeometry({unit: u, left: anchor.left, top: anchor.top, viewport: {width: window.innerWidth, height: window.innerHeight},
            columnTop: anchor.columnTop, carousel: anchor.carousel});
        if (g.state !== 'open') {
            panel.style.display = 'none';
            panel.setAttribute('data-dss-panel', g.state);
            return;
        }
        var widthUnits = g.width / u;
        panel.setAttribute('data-dss-panel', 'open');
        panel.setAttribute('data-dss-geometry', g.mode);
        panel.style.display = 'flex';
        panel.style.left = g.left + 'px';
        panel.style.top = g.top + 'px';
        panel.style.width = g.width + 'px';
        panel.style.height = g.height + 'px';
        var extra = Math.max(0, Math.floor(widthUnits - PANEL_BASE_UNITS)), roomy = widthUnits >= PANEL_ROOMY_UNITS;
        var key = g.mode + ' ' + Math.round(widthUnits) + 'x' + Math.round(g.height / u) + ' top=' + Math.round(g.top) +
            ' clearance=' + (g.clearance === null ? 'none' : Math.round(g.clearance)) + ' carousel=' + anchor.carousel.state;
        if (key !== lastGeometry) { lastGeometry = key; log('panel ' + key + ' unit=' + u); }
        panel.className = roomy ? 'dss-panel dss-roomy' : 'dss-panel';
        if (extra !== widthExtra) {
            widthExtra = extra;
            if (!rebuilding) { rebuilding = true; try { renderPanel(); } finally { rebuilding = false; } }
        }
    }

    function arrange() {
        layout = null;
        if (stopped) { return; }
        if (!present) { hide('view_absent'); return; }
        if (!available) { hide('account_unavailable'); return; }
        var column = doc.querySelector(columnSelector), neighbors, i;
        var carousel = carouselState(window, doc), carouselNode = carousel.state === 'found' ? carousel.node : null;
        if (sizeObserver) {
            if (column !== watchedColumn) {
                if (watchedColumn) { sizeObserver.unobserve(watchedColumn); }
                watchedColumn = column;
                if (column) { sizeObserver.observe(column); }
            }
            neighbors = Array.prototype.slice.call(doc.querySelectorAll(neighborSelector));
            if (carouselNode !== watchedCarousel) {
                if (watchedCarousel) { sizeObserver.unobserve(watchedCarousel); }
                watchedCarousel = carouselNode;
                if (carouselNode) { sizeObserver.observe(carouselNode); }
            }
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
            anchor = {left: m.left, top: m.top, unit: m.unit, columnTop: m.bounds ? m.bounds.top : null, carousel: carousel};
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

