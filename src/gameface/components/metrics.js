    // ---- Rendering -----------------------------------------------------------------------------
    // Shared column definitions (rem). A header and its data rows use the same definitions, so the
    // columns line up without an HTML table: each row is a single-line flex row of fixed-width cells.
    var VEHICLE_COLUMNS = [
        {key: 'name', label: 'Vehicle', width: 220, align: 'left', grow: 0.4},
        {key: 'tier', label: 'Tier', width: 42, align: 'center', grow: 0.04},
        {key: 'battles', label: 'Battles', width: 57, align: 'right', grow: 0.08},
        {key: 'win_rate', label: 'WR', width: 60, align: 'right', grow: 0.08},
        {key: 'average_damage_dealt', label: 'Avg. damage', width: 96, align: 'right', grow: 0.12},
        {key: 'damage_ratio', label: 'Dmg ratio', width: 72, align: 'right', grow: 0.08},
        {key: 'wn8', label: 'WN8*', width: 54, align: 'right', grow: 0.06},
        {key: 'wnx', label: 'WNX', width: 48, align: 'right', grow: 0.04},
        {key: 'average_base_xp', label: 'Avg. base XP', width: 93, align: 'right', grow: 0.1}
    ];
    var HISTORY_COLUMNS = [
        {key: 'time', label: 'Date / time', width: 83, align: 'left', grow: 0.06},
        {key: 'vehicle', label: 'Vehicle', width: 191, align: 'left', grow: 0.4},
        {key: 'map', label: 'Map', width: 115, align: 'left', grow: 0.25},
        {key: 'result', label: 'Result', width: 76, align: 'left', grow: 0.0},
        {key: 'damage', label: 'Damage', width: 54, align: 'right', grow: 0.07},
        {key: 'assist', label: 'Assist', width: 50, align: 'right', grow: 0.05},
        {key: 'frags', label: 'Frags', width: 39, align: 'right', grow: 0.03},
        {key: 'base_xp', label: 'Base XP', width: 51, align: 'right', grow: 0.06},
        {key: 'wn8', label: 'WN8*', width: 55, align: 'right', grow: 0.05},
        {key: 'wnx', label: 'WNX', width: 44, align: 'right', grow: 0.03}
    ];

    function note(parent, text) { return add(parent, 'p', 'dss-note', text); }
    // An empty state keeps its explanation and carries the dimmed Driftkings emblem above it.
    function emptyNote(parent, text) {
        var node = add(parent, 'p', 'dss-note dss-empty', text);
        icon(node, 'brand-emblem', 'dss-empty-mark');
        return node;
    }
    function sectionTitle(parent, text) { return add(parent, 'p', 'dss-section-title', text); }
    // A thin share bar. Only drawn for a real percentage; an unavailable value never gets a bar.
    function meter(parent, percent) {
        if (!finite(percent)) { return null; }
        var track = add(parent, 'span', 'dss-meter'), fill = add(track, 'span', 'dss-meter-fill');
        fill.style.width = Math.max(0, Math.min(100, percent)).toFixed(1) + '%';
        return track;
    }
    // Column width in rem: the design width plus a share of the room a wider panel offers (widthExtra, set by placePanel),
    // shared by the columns by their grow weight (the weights of a list add up to 1, the text columns take the most). At the Phase 14C panel width the extra is 0 and nothing changes.
    function columnWidth(column) { return column.width + Math.floor(widthExtra * (column.grow || 0)); }
    function cell(row, column, text, className) {
        var node = add(row, 'span', 'dss-cell dss-' + column.align + (className ? ' ' + className : ''), text);
        node.style.width = columnWidth(column) + 'rem';
        return node;
    }
    function headerRow(parent, columns, sortable) {
        var row = add(parent, 'div', 'dss-row dss-row-head');
        columns.forEach(function (column) {
            var node = add(row, 'span', 'dss-cell dss-' + column.align);
            node.style.width = columnWidth(column) + 'rem';
            if (sortable) {
                var label = column.label + (sort === column.key ? (descending ? ' v' : ' ^') : '');
                button(node, 'dss-sort', label, function () { chooseSort(column.key); });
            } else {
                node.textContent = column.label;
            }
        });
        return row;
    }
    // One group of statistics: label above value, four equal cards in one flex row. Entry: [label, text, title,
    // classification, percentage, icon, native icon key]. The percentage is drawn as a thin bar under the value; the icon sits inside the
    // label (positioned by CSS), so the label and the value stay the first two children of the card.
    function statRow(parent, entries, useNativeIcons) {
        var row = add(parent, 'div', 'dss-row dss-stats' + (useNativeIcons ? ' dss-overview-metrics' : ''));
        entries.forEach(function (item) {
            var stat = add(row, 'div', 'dss-stat');
            var label = add(stat, 'span', 'dss-label', item[0]);
            if (item[5]) {
                var fallback = icon(label, item[5]);
                if (useNativeIcons && item[6]) { nativeStatIcon(label, fallback, item[6]); }
            }
            paint(add(stat, 'span', 'dss-value', item[1]), item[3]);
            if (item[4] !== undefined) { meter(stat, item[4]); }
            if (item[2]) { stat.title = item[2]; }
        });
        return row;
    }
    // A headline card: the same label/value structure as a statistic card plus room for a chart or a caption.
    function heroCard(row, className, label, text, title, classification, iconName, readable) {
        var stat = add(row, 'div', 'dss-stat dss-hero ' + className);
        icon(add(stat, 'span', 'dss-label', label), iconName);
        (readable ? paintReadable : paint)(add(stat, 'span', 'dss-value', text), classification);
        if (title) { stat.title = title; }
        return stat;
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
