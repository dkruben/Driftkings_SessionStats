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
            item.glyph.className = 'dss-ico dss-ico-nav-' + item.area + (active ? '-active' : '') + ' dss-glyph dss-glyph-' + item.area;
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

