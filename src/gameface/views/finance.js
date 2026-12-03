    // ---- Finance (Phase 10D). Values come from the bounded finance operation only. Null is unknown and shown as a
    // dash in the unavailable colour; a numeric zero is shown as zero. Bars are scaled to the largest verified
    // expense, never to a share of the total, so no percentage is derived from incomplete coverage.
    var FINANCE_VEHICLE_COLUMNS = [
        {key: 'name', label: 'Vehicle', width: 170, align: 'left'},
        {key: 'battles', label: 'Battles', width: 64, align: 'right'},
        {key: 'gross', label: 'Gross', width: 88, align: 'right'},
        {key: 'expenses', label: 'Expenses', width: 88, align: 'right'},
        {key: 'net', label: 'Net', width: 88, align: 'right'},
        {key: 'matched', label: 'Matched', width: 72, align: 'right'}
    ];
    var FINANCE_BATTLE_COLUMNS = [
        {key: 'time', label: 'Time', width: 116, align: 'left'},
        {key: 'vehicle', label: 'Vehicle', width: 128, align: 'left'},
        {key: 'gross', label: 'Gross', width: 72, align: 'right'},
        {key: 'expenses', label: 'Expenses', width: 78, align: 'right'},
        {key: 'net', label: 'Net', width: 76, align: 'right'},
        {key: 'reserve', label: 'Reserve', width: 72, align: 'right'},
        {key: 'source', label: 'Source', width: 60, align: 'left'},
        {key: 'status', label: 'Reconciliation', width: 112, align: 'left'}
    ];
    var RECONCILIATION_LABELS = {match: 'Match', mismatch: 'Mismatch', native_only: 'Native only',
        derived_only: 'Derived only', unavailable: 'Unavailable'};
    var EXPENSE_ROWS = [['ammunition', 'Ammunition'], ['repair', 'Repairs'], ['consumables', 'Consumables']];
    var EXPENSE_ICONS = {ammunition: 'fin-ammunition', repair: 'fin-repairs', consumables: 'fin-consumables'};
    var EXPENSE_SHARE_CLASS = {ammunition: 'dss-share-ammo', repair: 'dss-share-repair', consumables: 'dss-share-cons'};

    // Income and profit use the positive colour; expenses and losses use the negative colour; zero and
    // informational values stay neutral; unknown values use the unavailable colour.
    function financeTone(node, value, kind) {
        var colors = palette && palette.interface ? palette.interface : {};
        if (!finite(value)) {
            node.className = (node.className + ' dss-muted').trim();
            if (palette && palette.unavailable) { node.style.color = palette.unavailable; }
            return;
        }
        if (value === 0 || kind === 'neutral') { return; }
        // Expenses are costs: a positive expense is shown negative. Income, profit and loss follow their sign.
        var negative = kind === 'cost' ? value > 0 : value < 0;
        if (negative) {
            if (colors.negative) { node.style.color = colors.negative; } else { node.className += ' dss-bad'; }
        } else if (colors.positive) { node.style.color = colors.positive; } else { node.className += ' dss-good'; }
    }
    function creditText(value) {
        if (!finite(value)) { return DASH; }
        var rounded = Math.round(value);
        return (rounded < 0 ? '-' : '') + formatNumber(Math.abs(rounded));
    }
    function ofText(count, total) { return finite(count) ? formatNumber(count) + ' of ' + formatNumber(total) : DASH; }
    // "on 12 of 14 battles", or an explicit "coverage unavailable" when the count is unknown (never a guessed zero).
    function captionText(count, total) { return finite(count) ? 'on ' + formatNumber(count) + ' of ' + formatNumber(total) + ' battles' : 'coverage unavailable'; }
    function financeHeadline(parent, s) {
        var matched = s.matched || {}, gross = s.gross || {}, net = s.net || {}, reserve = s.reserve || {};
        var row = add(parent, 'div', 'dss-row dss-stats dss-headline');
        var netIcon = !finite(net.value) || net.value === 0 ? 'fin-credits' : net.value > 0 ? 'fin-profit' : 'fin-loss';
        var values = [
            ['Gross income', creditText(gross.value), 'Gross on ' + ofText(gross.eligible_battles, s.battles) + ' battles', 'income', gross.value, 'fin-credits',
                captionText(gross.eligible_battles, s.battles)],
            ['Expenses (matched)', creditText(matched.total_expenses), 'Matched battles: ' + ofText(matched.battles, s.battles), 'cost', matched.total_expenses, 'fin-expenses',
                captionText(matched.battles, s.battles)],
            ['Net profit or loss', creditText(net.value), 'Net on ' + ofText(net.eligible_battles, s.battles) + ' battles', 'signed', net.value, netIcon,
                captionText(net.eligible_battles, s.battles)],
            ['Average net', creditText(s.average_net), 'Average over battles with a net value', 'signed', s.average_net, 'fin-credits',
                finite(net.eligible_battles) ? 'per battle, ' + formatNumber(net.eligible_battles) + ' with a net' : 'coverage unavailable']
        ];
        values.forEach(function (item) {
            // The net card carries a green or red top accent only when its value is a real non-zero credit amount.
            var tone = item[3] === 'signed' && finite(item[4]) && item[4] !== 0 ?
                (item[4] > 0 ? ' dss-stat-net-up' : ' dss-stat-net-down') : '';
            var stat = add(row, 'div', 'dss-stat dss-hero dss-fin-hero' + (item[0] === 'Net profit or loss' ? ' dss-fin-main' : '') + tone);
            icon(add(stat, 'span', 'dss-label', item[0]), item[5]);
            var node = add(stat, 'span', 'dss-value', item[1]);
            financeTone(node, item[4], item[3]);
            stat.title = item[2];
            add(stat, 'span', 'dss-caption', item[6]);   // the battles each headline value actually covers
        });
        return row;
    }
    function financeCounts(parent, s) {
        var net = s.net || {}, reserve = s.reserve || {}, row = add(parent, 'div', 'dss-row dss-stats');
        var hasNet = finite(net.eligible_battles) && net.eligible_battles > 0;
        var counts = [
            ['Profitable', hasNet ? formatNumber(s.profitable_battles) : DASH, 'Battles with a positive net', 'income', hasNet ? s.profitable_battles : null, 'fin-profit'],
            ['Loss-making', hasNet ? formatNumber(s.loss_battles) : DASH, 'Battles with a negative net', 'cost', hasNet ? s.loss_battles : null, 'fin-loss'],
            ['Break-even', hasNet ? formatNumber(s.break_even_battles) : DASH, 'Battles with zero net', 'neutral', hasNet ? s.break_even_battles : null, 'stat-draw'],
            ['Reserve (not in net)', creditText(reserve.value), 'Informational reserve credits; never subtracted from net', 'neutral', reserve.value, 'fin-reserve']
        ];
        counts.forEach(function (item, index) {
            // The reserve card is visually separate: it is informational and never part of net.
            var stat = add(row, 'div', index === 3 ? 'dss-stat dss-stat-reserve' : 'dss-stat');
            icon(add(stat, 'span', 'dss-label', item[0]), item[5]);
            var node = add(stat, 'span', 'dss-value', item[1]);
            financeTone(node, item[4], item[3]);
            stat.title = item[2];
        });
        return row;
    }
    function financeCoverage(parent, s) {
        var total = s.battles, matched = s.matched || {}, gross = s.gross || {}, net = s.net || {};
        sectionTitle(parent, 'Coverage');
        if (finite(total) && total > 0 && finite(matched.battles)) {
            var line = add(parent, 'div', 'dss-coverage');
            icon(add(line, 'span', 'dss-coverage-text', 'Matched ' + ofText(matched.battles, total)), 'fin-coverage');
            var track = add(line, 'span', 'dss-coverage-track'), fill = add(track, 'span', 'dss-coverage-fill');
            fill.style.width = Math.max(0, Math.min(100, 100 * matched.battles / total)).toFixed(1) + '%';
        }
        note(parent, 'Coverage: gross ' + ofText(gross.eligible_battles, total) + ' battles · net ' +
            ofText(net.eligible_battles, total) + ' · matched ' + ofText(matched.battles, total) +
            ' (gross, expenses and net on the same battles)');
        if (total > 0 && (matched.battles || 0) < total) {
            note(parent, 'Partial coverage: independent totals cover different battles and are not a reconciled statement.');
        }
        if (!(net.eligible_battles > 0)) {
            note(parent, total > 0 ? 'No eligible net values: no profit or loss conclusion.' : 'No battles in this period.');
        }
        var sources = s.net_source || {};
        if ((sources.native || 0) + (sources.derived || 0) > 0) {
            note(parent, 'Net source: native ' + formatNumber(sources.native || 0) + ' · derived ' +
                formatNumber(sources.derived || 0));
        }
    }
    // Distribution of the verified expenses: one bar split by category. It is drawn only when every category is known and
    // covers the same battles, so the shares compare like with like; otherwise it says why it is not drawn.
    function expenseDistribution(parent, expenses) {
        var parts = [], base = null, comparable = true, any = false, sum = 0;
        EXPENSE_ROWS.forEach(function (item) {
            var metric = expenses[item[0]] || {};
            if (!finite(metric.value)) { comparable = false; return; }
            any = true;
            if (base === null) { base = metric.eligible_battles; } else if (metric.eligible_battles !== base) { comparable = false; }
            sum += metric.value;
            parts.push({value: metric.value, className: EXPENSE_SHARE_CLASS[item[0]], label: item[1]});
        });
        if (!any || sum <= 0) { return; }
        if (!comparable) { note(parent, 'Distribution not drawn: the categories are not all known on the same battles.'); return; }
        shareBar(parent, parts);
        var key = add(parent, 'div', 'dss-row dss-share-key');
        parts.forEach(function (part) {
            add(key, 'span', 'dss-share-item ' + part.className, part.label + ' ' + (100 * part.value / sum).toFixed(0) + '%');
        });
    }
    function financeExpenses(parent, s) {
        var expenses = s.expenses || {}, largest = 0, i;
        for (i = 0; i < EXPENSE_ROWS.length; i++) {
            var metric = expenses[EXPENSE_ROWS[i][0]] || {};
            if (finite(metric.value) && metric.value > largest) { largest = metric.value; }
        }
        sectionTitle(parent, 'Expense breakdown');
        add(parent, 'p', 'dss-muted', 'Verified expenses only; bars are scaled to the largest.');
        expenseDistribution(parent, expenses);
        EXPENSE_ROWS.forEach(function (item) {
            var metric = expenses[item[0]] || {}, row = add(parent, 'div', 'dss-row dss-expense');
            icon(add(row, 'span', 'dss-expense-label', item[1]), EXPENSE_ICONS[item[0]]);
            var value = add(row, 'span', 'dss-expense-value', creditText(metric.value));
            financeTone(value, metric.value, 'cost');
            var track = add(row, 'span', 'dss-fin-track');
            var fill = add(track, 'span', 'dss-fin-fill');
            if (palette && palette.interface && palette.interface.negative) { fill.style.background = palette.interface.negative; }
            if (finite(metric.value) && largest > 0) { fill.style.width = (100 * metric.value / largest).toFixed(1) + '%'; }
            else { fill.style.width = '0%'; }
            add(row, 'span', 'dss-muted', ofText(metric.eligible_battles, s.battles));
        });
    }
    function financeVehicles(parent, vehicles, s) {
        var items = vehicles.items || [], total = finite(vehicles.total) ? vehicles.total : items.length;
        sectionTitle(parent, 'Vehicle profitability');
        add(parent, 'p', 'dss-muted', 'Matched totals per vehicle.');
        if (items.length === 0) { note(parent, 'No vehicles in this period.'); return; }
        var list = add(parent, 'div', 'dss-list');
        list.setAttribute('aria-label', 'Vehicle profitability');
        headerRow(list, FINANCE_VEHICLE_COLUMNS, false);
        items.forEach(function (item) {
            var v = item.vehicle || {}, sum = item.summary || {}, id = v.vehicle_id;
            var matched = sum.matched || {}, row = add(list, 'div', 'dss-row dss-row-body');
            row.addEventListener('click', function () { openVehicle(id); });
            var nameCell = cell(row, FINANCE_VEHICLE_COLUMNS[0], '', 'dss-name');
            button(nameCell, 'dss-vehicle', vehicleLabel(v, id), function (event) {
                if (event && event.stopPropagation) { event.stopPropagation(); }
                openVehicle(id);
            });
            cell(row, FINANCE_VEHICLE_COLUMNS[1], formatNumber(sum.battles));
            financeTone(cell(row, FINANCE_VEHICLE_COLUMNS[2], creditText(sum.gross ? sum.gross.value : null)),
                sum.gross ? sum.gross.value : null, 'income');
            financeTone(cell(row, FINANCE_VEHICLE_COLUMNS[3], creditText(matched.total_expenses)),
                matched.total_expenses, 'cost');
            financeTone(cell(row, FINANCE_VEHICLE_COLUMNS[4], creditText(sum.net ? sum.net.value : null)),
                sum.net ? sum.net.value : null, 'signed');
            cell(row, FINANCE_VEHICLE_COLUMNS[5], ofText(matched.battles, sum.battles));
        });
        if (total > items.length) {
            note(parent, 'Showing ' + formatNumber(items.length) + ' of ' + formatNumber(total) +
                ' vehicles (most battles first). Other vehicles are not listed here.');
        }
    }
    function financeBattles(parent, page, names) {
        sectionTitle(parent, 'Battle details');
        if (page.total === 0) { note(parent, 'No battles in this period.'); return; }
        var list = add(parent, 'div', 'dss-list');
        list.setAttribute('aria-label', 'Battle financial details');
        headerRow(list, FINANCE_BATTLE_COLUMNS, false);
        page.items.forEach(function (item) {
            var row = add(list, 'div', 'dss-row dss-row-body');
            var net = item.effective_net;
            cell(row, FINANCE_BATTLE_COLUMNS[0], formatTime(item.battle_started_at));
            cell(row, FINANCE_BATTLE_COLUMNS[1], names[item.vehicle_id] || ('Vehicle ' + item.vehicle_id));
            financeTone(cell(row, FINANCE_BATTLE_COLUMNS[2], creditText(item.gross)), item.gross, 'income');
            financeTone(cell(row, FINANCE_BATTLE_COLUMNS[3], creditText(item.total_expenses)), item.total_expenses, 'cost');
            financeTone(cell(row, FINANCE_BATTLE_COLUMNS[4], creditText(net)), net, 'signed');
            financeTone(cell(row, FINANCE_BATTLE_COLUMNS[5], creditText(item.reserve)), item.reserve, 'neutral');
            cell(row, FINANCE_BATTLE_COLUMNS[6], item.net_source || DASH);
            var status = RECONCILIATION_LABELS[item.reconciliation] || DASH;
            var statusNode = cell(row, FINANCE_BATTLE_COLUMNS[7], status, 'dss-recon dss-recon-' + (item.reconciliation || 'unavailable'));
            if (item.reconciliation === 'mismatch' && palette && palette.interface && palette.interface.negative) {
                statusNode.style.color = palette.interface.negative;   // both values kept; the disagreement is shown
            } else if (item.reconciliation === 'mismatch') {
                statusNode.className += ' dss-bad';
            }
        });
        pager(pagerBar, page, 'battles');
    }
    function financeBody(parent, value) {
        var s = value.summary || {}, vehicles = value.vehicles || {}, names = {};
        (vehicles.items || []).forEach(function (item) {
            if (item.vehicle && item.vehicle.vehicle_id) { names[item.vehicle.vehicle_id] = vehicleLabel(item.vehicle, item.vehicle.vehicle_id); }
        });
        if (!s.battles) { emptyNote(parent, 'No battles in this period.'); }
        financeHeadline(parent, s);
        financeCounts(parent, s);
        financeCoverage(parent, s);
        financeExpenses(parent, s);
        financeVehicles(parent, vehicles, s);
        financeBattles(parent, value.page || {total: 0, items: []}, names);
    }

