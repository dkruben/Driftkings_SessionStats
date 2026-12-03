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
            var resultCell = cell(row, HISTORY_COLUMNS[3], resultLabel(item.result),
                (resultClass(item.result) + ' dss-pill').trim());
            paintResult(resultCell, item.result);
            if (known) { icon(resultCell, 'stat-' + item.result, 'dss-res-ico'); }
            cell(row, HISTORY_COLUMNS[4], formatNumber(item.damage_dealt));
            cell(row, HISTORY_COLUMNS[5], formatNumber(item.assistance_total));
            cell(row, HISTORY_COLUMNS[6], formatNumber(item.kills));
            cell(row, HISTORY_COLUMNS[7], formatNumber(item.base_xp));
            paint(cell(row, HISTORY_COLUMNS[8], formatNumber(ratingValue(item.wn8))), item.classes ? item.classes.wn8 : null);
            paint(cell(row, HISTORY_COLUMNS[9], formatNumber(ratingValue(item.wnx))), item.classes ? item.classes.wnx : null);
        });
        pager(pagerBar, page, 'battles');
    }

