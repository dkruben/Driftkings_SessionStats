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

