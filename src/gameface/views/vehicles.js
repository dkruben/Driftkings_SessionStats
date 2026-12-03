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
            if (v.class && CLASS_CHIPS[v.class]) {   // class indicator: a short chip, the full class name on hover
                add(nameCell, 'span', 'dss-class dss-class-' + v.class.replace(/[^A-Za-z]/g, ''), CLASS_CHIPS[v.class]).title =
                    classLabel(v.class);
            }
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
