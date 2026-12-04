    function vehiclesBody(parent, page) {
        if (page.total === 0) {
            note(parent, searchText || tier !== null || vehicleClass ?
                'No vehicles match the search or filter.' : 'No vehicles in this period.');
            return;
        }
        var list = add(parent, 'div', 'dss-list dss-vehicles-list');
        list.setAttribute('aria-label', 'Vehicle statistics');
        list.setAttribute('tabindex', '0');
        headerRow(list, VEHICLE_COLUMNS, true);
        page.items.forEach(function (item, index) {
            var v = item.vehicle || {}, s = item.summary || {}, id = v.vehicle_id, classes = s.classes || {};
            var row = add(list, 'div', 'dss-row dss-row-body' + (index % 2 ? ' dss-row-alt' : ''));
            row.addEventListener('click', function () { openVehicle(id); });
            var nameCell = cell(row, VEHICLE_COLUMNS[0], '', 'dss-name');
            vehicleIdentity(nameCell, v, id, 'list', function (event) {
                if (event && event.stopPropagation) { event.stopPropagation(); }
                openVehicle(id);
            });
            cell(row, VEHICLE_COLUMNS[1], vehicleTierLabel(v.tier), 'dss-gold');
            cell(row, VEHICLE_COLUMNS[2], formatNumber(s.battles));
            paintReadable(cell(row, VEHICLE_COLUMNS[3], formatPercent(s.win_rate)), classes.win_rate);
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
        var header = add(parent, 'div', 'dss-row dss-subhead dss-vehicle-detail');
        vehicleIdentity(header, v, vehicleId, 'detail');
        button(header, 'dss-back', 'Back to vehicles', function () {
            if (stopped) { return; }
            area = 'vehicles'; vehicleId = null; offset = 0;
            renderPanel(); pump();
        });
        if (!v.name) { note(parent, 'Vehicle metadata unavailable.'); }
        if (s.battles === 0) { note(parent, 'No battles for this vehicle in this period.'); }
        overviewBody(parent, s);
    }
