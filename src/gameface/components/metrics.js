    // ---- Rendering -----------------------------------------------------------------------------
    // Shared column definitions (rem). A header and its data rows use the same definitions, so the
    // columns line up without an HTML table: each row is a single-line flex row of fixed-width cells.
    var VEHICLE_COLUMNS = [
        {key: 'name', label: 'Vehicle', width: 154, align: 'left'},
        {key: 'tier', label: 'Tier', width: 50, align: 'center'},
        {key: 'battles', label: 'Battles', width: 76, align: 'right'},
        {key: 'win_rate', label: 'WR', width: 60, align: 'right'},
        {key: 'average_damage_dealt', label: 'Avg. damage', width: 106, align: 'right'},
        {key: 'damage_ratio', label: 'Dmg ratio', width: 78, align: 'right'},
        {key: 'wn8', label: 'WN8*', width: 54, align: 'right'},
        {key: 'wnx', label: 'WNX', width: 48, align: 'right'},
        {key: 'average_base_xp', label: 'Avg. base XP', width: 106, align: 'right'}
    ];
    var HISTORY_COLUMNS = [
        {key: 'time', label: 'Time', width: 112, align: 'left'},
        {key: 'vehicle', label: 'Vehicle', width: 148, align: 'left'},
        {key: 'map', label: 'Map', width: 88, align: 'left'},
        {key: 'result', label: 'Result', width: 76, align: 'left'},
        {key: 'damage', label: 'Damage', width: 58, align: 'right'},
        {key: 'assist', label: 'Assist', width: 50, align: 'right'},
        {key: 'frags', label: 'Frags', width: 42, align: 'right'},
        {key: 'base_xp', label: 'Base XP', width: 58, align: 'right'},
        {key: 'wn8', label: 'WN8*', width: 50, align: 'right'},
        {key: 'wnx', label: 'WNX', width: 46, align: 'right'}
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
    // One group of statistics: label above value, four equal cards in one flex row. Entry: [label, text, title,
    // classification, percentage, icon]. The percentage is drawn as a thin bar under the value; the icon sits inside the
    // label (positioned by CSS), so the label and the value stay the first two children of the card.
    function statRow(parent, entries) {
        var row = add(parent, 'div', 'dss-row dss-stats');
        entries.forEach(function (item) {
            var stat = add(row, 'div', 'dss-stat');
            var label = add(stat, 'span', 'dss-label', item[0]);
            if (item[5]) { icon(label, item[5]); }
            paint(add(stat, 'span', 'dss-value', item[1]), item[3]);
            if (item[4] !== undefined) { meter(stat, item[4]); }
            if (item[2]) { stat.title = item[2]; }
        });
        return row;
    }
    // A headline card: the same label/value structure as a statistic card plus room for a chart or a caption.
    function heroCard(row, className, label, text, title, classification, iconName) {
        var stat = add(row, 'div', 'dss-stat dss-hero ' + className);
        icon(add(stat, 'span', 'dss-label', label), iconName);
        paint(add(stat, 'span', 'dss-value', text), classification);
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
