    function historyBody(parent, page) {
        if (page.total === 0) { note(parent, 'No battles in this period.'); return; }
        var list = add(parent, 'div', 'dss-list dss-history-list');
        list.setAttribute('aria-label', 'Battle history');
        list.setAttribute('tabindex', '0');
        headerRow(list, HISTORY_COLUMNS, false);
        page.items.forEach(function (item, index) {
            var v = item.vehicle || {};
            var known = item.result === 'victory' || item.result === 'defeat' || item.result === 'draw';
            var row = add(list, 'div', 'dss-row dss-row-body' + (index % 2 ? ' dss-row-alt' : '') +
                (known ? ' dss-res-' + item.result : ''));
            var stamp = formatTime(item.battle_started_at), parts = stamp.split(' ');
            var dateCell = cell(row, HISTORY_COLUMNS[0], '', 'dss-history-date');
            dateCell.title = stamp;
            add(dateCell, 'span', 'dss-history-day', parts[0]);
            if (parts[1]) { add(dateCell, 'span', 'dss-history-time', parts[1]); }
            vehicleIdentity(cell(row, HISTORY_COLUMNS[1], ''), v, item.vehicle_id, 'compact');
            cell(row, HISTORY_COLUMNS[2], item.map_name || DASH, 'dss-history-map').title = item.map_name || '';
            var resultCell = cell(row, HISTORY_COLUMNS[3], resultLabel(item.result),
                (resultClass(item.result) + ' dss-pill').trim());
            paintResult(resultCell, item.result);
            if (known) { icon(resultCell, 'stat-' + item.result, 'dss-res-ico'); }
            cell(row, HISTORY_COLUMNS[4], formatNumber(item.damage_dealt), 'dss-history-damage');
            cell(row, HISTORY_COLUMNS[5], formatNumber(item.assistance_total), 'dss-history-stat');
            cell(row, HISTORY_COLUMNS[6], formatNumber(item.kills), 'dss-history-stat');
            cell(row, HISTORY_COLUMNS[7], formatNumber(item.base_xp), 'dss-history-stat');
            var wn8Class = item.classes && item.classes.wn8;
            var wn8 = cell(row, HISTORY_COLUMNS[8], formatNumber(ratingValue(item.wn8)), 'dss-history-wn8');
            if (wn8Class && wn8Class.label) { wn8.title = wn8Class.label; }
            paint(wn8, wn8Class);
            paint(cell(row, HISTORY_COLUMNS[9], formatNumber(ratingValue(item.wnx))), item.classes ? item.classes.wnx : null);
        });
        pager(pagerBar, page, 'battles');
    }

