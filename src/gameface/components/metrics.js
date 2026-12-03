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
