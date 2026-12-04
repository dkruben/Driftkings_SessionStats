    // Values come from the bounded finance operation. Unknown amounts use a dash; numeric zero stays visible.
    var FINANCE_VEHICLE_COLUMNS = [
        {key: 'name', label: 'Vehicle', width: 220, align: 'left', grow: 0.4},
        {key: 'battles', label: 'Battles', width: 64, align: 'right', grow: 0.08},
        {key: 'gross', label: 'Gross', width: 88, align: 'right', grow: 0.15},
        {key: 'expenses', label: 'Matched expenses', width: 110, align: 'right', grow: 0.17},
        {key: 'net', label: 'Net', width: 88, align: 'right', grow: 0.12},
        {key: 'matched', label: 'Matched', width: 72, align: 'right', grow: 0.08}
    ];
    var FINANCE_BATTLE_COLUMNS = [
        {key: 'time', label: 'Date / time', width: 79, align: 'left', grow: 0.1},
        {key: 'vehicle', label: 'Vehicle', width: 180, align: 'left', grow: 0.3},
        {key: 'gross', label: 'Gross', width: 68, align: 'right', grow: 0.12},
        {key: 'expenses', label: 'Expenses', width: 73, align: 'right', grow: 0.12},
        {key: 'net', label: 'Net', width: 70, align: 'right', grow: 0.1},
        {key: 'reserve', label: 'Reserve', width: 67, align: 'right', grow: 0.1},
        {key: 'source', label: 'Source', width: 52, align: 'left', grow: 0.06},
        {key: 'status', label: 'Reconciliation', width: 133, align: 'left', grow: 0.1}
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
    function creditText(value, signed) {
        if (!finite(value)) { return DASH; }
        var rounded = Math.round(value);
        return (rounded < 0 ? '-' : (signed && rounded > 0 ? '+' : '')) + formatNumber(Math.abs(rounded));
    }
    function ofText(count, total) { return finite(count) ? formatNumber(count) + ' of ' + formatNumber(total) : DASH; }
    // "on 12 of 14 battles", or an explicit "coverage unavailable" when the count is unknown (never a guessed zero).
    function captionText(count, total) { return finite(count) ? 'on ' + formatNumber(count) + ' of ' + formatNumber(total) + ' battles' : 'coverage unavailable'; }
    function financeHeadline(parent, s) {
        var matched = s.matched || {}, gross = s.gross || {}, net = s.net || {};
        var netRow = add(parent, 'div', 'dss-row dss-stats dss-headline dss-fin-net-row');
        var inputs = add(parent, 'div', 'dss-row dss-stats dss-fin-inputs');
        var netIcon = !finite(net.value) || net.value === 0 ? 'fin-credits' : net.value > 0 ? 'fin-profit' : 'fin-loss';
        var values = [
            ['Gross income', 'Gross on ' + ofText(gross.eligible_battles, s.battles) + ' battles', 'income', gross.value, 'fin-credits',
                captionText(gross.eligible_battles, s.battles)],
            ['Expenses (matched)', 'Matched battles: ' + ofText(matched.battles, s.battles), 'cost', matched.total_expenses, 'fin-expenses',
                captionText(matched.battles, s.battles)],
            ['Net profit or loss', 'Net on ' + ofText(net.eligible_battles, s.battles) + ' battles', 'signed', net.value, netIcon,
                captionText(net.eligible_battles, s.battles)],
            ['Average net', 'Average over battles with a net value', 'signed', s.average_net, 'fin-credits',
                'Per battle · ' + captionText(net.eligible_battles, s.battles)]
        ];
        values.forEach(function (item) {
            var signed = item[2] === 'signed', main = item[0] === 'Net profit or loss';
            var tone = main && finite(item[3]) && item[3] !== 0 ?
                (item[3] > 0 ? ' dss-stat-net-up' : ' dss-stat-net-down') : '';
            var stat = add(signed ? netRow : inputs, 'div',
                'dss-stat dss-hero dss-fin-hero' + (main ? ' dss-fin-main' : '') + tone);
            var label = add(stat, 'span', 'dss-label', item[0]);
            var fallback = icon(label, item[4]);
            if (item[4] === 'fin-credits') { nativeStatIcon(label, fallback, 'credits'); }
            financeTone(add(stat, 'span', 'dss-value', creditText(item[3], signed)), item[3], item[2]);
            stat.title = item[1];
            add(stat, 'span', 'dss-caption', item[5]);
        });
    }
    function financeCounts(parent, s) {
        var net = s.net || {}, row = add(parent, 'div', 'dss-row dss-stats dss-fin-counts');
        var hasNet = finite(net.eligible_battles) && net.eligible_battles > 0;
        var counts = [
            ['Profitable', hasNet ? formatNumber(s.profitable_battles) : DASH, 'Battles with a positive net', 'income', hasNet ? s.profitable_battles : null, 'fin-profit'],
            ['Loss-making', hasNet ? formatNumber(s.loss_battles) : DASH, 'Battles with a negative net', 'cost', hasNet ? s.loss_battles : null, 'fin-loss'],
            ['Break-even', hasNet ? formatNumber(s.break_even_battles) : DASH, 'Battles with zero net', 'neutral', hasNet ? s.break_even_battles : null, 'stat-draw']
        ];
        counts.forEach(function (item) {
            var stat = add(row, 'div', 'dss-stat');
            icon(add(stat, 'span', 'dss-label', item[0]), item[5]);
            var node = add(stat, 'span', 'dss-value', item[1]);
            financeTone(node, item[4], item[3]);
            stat.title = item[2];
        });
    }
    function financeReserve(parent, s) {
        var reserve = s.reserve || {};
        var row = add(parent, 'div', 'dss-row dss-stats dss-fin-reserve-row');
        var stat = add(row, 'div', 'dss-stat dss-stat-reserve');
        icon(add(stat, 'span', 'dss-label', 'Reserve (not in net)'), 'fin-reserve');
        financeTone(add(stat, 'span', 'dss-value', creditText(reserve.value)), reserve.value, 'neutral');
        add(stat, 'span', 'dss-caption', captionText(reserve.eligible_battles, s.battles));
    }
    function financeCoverage(parent, s) {
        var total = s.battles, matched = s.matched || {}, gross = s.gross || {}, net = s.net || {};
        sectionTitle(parent, 'Coverage');
        var line = add(parent, 'div', 'dss-row dss-coverage');
        icon(add(line, 'span', 'dss-coverage-text', 'Matched ' + ofText(matched.battles, total)), 'fin-coverage');
        add(line, 'span', 'dss-fin-coverage-count', 'Gross ' + ofText(gross.eligible_battles, total));
        add(line, 'span', 'dss-fin-coverage-count', 'Net ' + ofText(net.eligible_battles, total));
        if (finite(total) && total > 0 && finite(matched.battles)) {
            var track = add(parent, 'div', 'dss-coverage-track'), fill = add(track, 'span', 'dss-coverage-fill');
            fill.style.width = Math.max(0, Math.min(100, 100 * matched.battles / total)).toFixed(1) + '%';
        }
        note(parent, 'Matched: gross, expenses and net on the same battles.');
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
        var reconciliation = s.reconciliation || {}, states = [];
        Object.keys(RECONCILIATION_LABELS).forEach(function (key) {
            if (finite(reconciliation[key]) && reconciliation[key] > 0) {
                states.push(RECONCILIATION_LABELS[key] + ' ' + formatNumber(reconciliation[key]));
            }
        });
        if (states.length) { note(parent, 'Reconciliation: ' + states.join(' · ')); }
    }
    // The existing chart compares verified category totals only when every category is known and coverage counts agree.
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
        if (!comparable) { note(parent, 'Distribution not drawn: category values are missing or coverage counts differ.'); return; }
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
            add(row, 'span', 'dss-fin-expense-coverage dss-muted', ofText(metric.eligible_battles, s.battles));
        });
        var matched = s.matched || {};
        var total = add(parent, 'div', 'dss-row dss-fin-expense-total');
        add(total, 'span', 'dss-expense-label', 'Total expenses (matched)');
        financeTone(add(total, 'span', 'dss-expense-value', creditText(matched.total_expenses)),
            matched.total_expenses, 'cost');
        add(total, 'span', 'dss-fin-expense-coverage dss-muted', ofText(matched.battles, s.battles));
    }
    function financeVehicles(parent, vehicles) {
        var items = vehicles.items || [], total = finite(vehicles.total) ? vehicles.total : items.length;
        sectionTitle(parent, 'Vehicle profitability');
        add(parent, 'p', 'dss-muted', 'Gross and net show their own coverage. Expenses use matched battles.');
        if (items.length === 0) { note(parent, 'No vehicles in this period.'); return; }
        var list = add(parent, 'div', 'dss-list dss-fin-table dss-fin-vehicles');
        list.setAttribute('aria-label', 'Vehicle profitability');
        list.setAttribute('tabindex', '0');
        headerRow(list, FINANCE_VEHICLE_COLUMNS, false);
        items.forEach(function (item, i) {
            var v = item.vehicle || {}, sum = item.summary || {}, id = v.vehicle_id;
            var matched = sum.matched || {}, gross = sum.gross || {}, net = sum.net || {};
            var row = add(list, 'div', 'dss-row dss-row-body' + (i % 2 ? ' dss-row-alt' : ''));
            row.addEventListener('click', function () { openVehicle(id); });
            var nameCell = cell(row, FINANCE_VEHICLE_COLUMNS[0], '', 'dss-name');
            vehicleIdentity(nameCell, v, id, 'compact', function (event) {
                if (event && event.stopPropagation) { event.stopPropagation(); }
                openVehicle(id);
            });
            cell(row, FINANCE_VEHICLE_COLUMNS[1], formatNumber(sum.battles));
            var grossCell = cell(row, FINANCE_VEHICLE_COLUMNS[2], '', 'dss-fin-stack');
            financeTone(add(grossCell, 'span', 'dss-fin-table-value', creditText(gross.value)), gross.value, 'income');
            add(grossCell, 'span', 'dss-fin-table-caption', ofText(gross.eligible_battles, sum.battles));
            financeTone(cell(row, FINANCE_VEHICLE_COLUMNS[3], creditText(matched.total_expenses)),
                matched.total_expenses, 'cost');
            var netCell = cell(row, FINANCE_VEHICLE_COLUMNS[4], '', 'dss-fin-stack');
            financeTone(add(netCell, 'span', 'dss-fin-table-value', creditText(net.value, true)), net.value, 'signed');
            add(netCell, 'span', 'dss-fin-table-caption', ofText(net.eligible_battles, sum.battles));
            cell(row, FINANCE_VEHICLE_COLUMNS[5], ofText(matched.battles, sum.battles));
        });
        if (total > items.length) {
            note(parent, 'Showing ' + formatNumber(items.length) + ' of ' + formatNumber(total) +
                ' vehicles (most battles first). Other vehicles are not listed here.');
        }
    }
    function financeBattles(parent, page, vehicleMetadata) {
        sectionTitle(parent, 'Battle details');
        if (page.total === 0) { note(parent, 'No battles in this period.'); return; }
        var list = add(parent, 'div', 'dss-list dss-fin-table dss-fin-battles');
        list.setAttribute('aria-label', 'Battle financial details');
        list.setAttribute('tabindex', '0');
        headerRow(list, FINANCE_BATTLE_COLUMNS, false);
        page.items.forEach(function (item, i) {
            var row = add(list, 'div', 'dss-row dss-row-body' + (i % 2 ? ' dss-row-alt' : ''));
            var net = item.effective_net;
            var time = formatTime(item.battle_started_at);
            cell(row, FINANCE_BATTLE_COLUMNS[0], time, 'dss-fin-time').title = time;
            vehicleIdentity(cell(row, FINANCE_BATTLE_COLUMNS[1], ''), vehicleMetadata[item.vehicle_id] || {},
                item.vehicle_id, 'compact');
            financeTone(cell(row, FINANCE_BATTLE_COLUMNS[2], creditText(item.gross)), item.gross, 'income');
            financeTone(cell(row, FINANCE_BATTLE_COLUMNS[3], creditText(item.total_expenses)), item.total_expenses, 'cost');
            financeTone(cell(row, FINANCE_BATTLE_COLUMNS[4], creditText(net, true)), net, 'signed');
            financeTone(cell(row, FINANCE_BATTLE_COLUMNS[5], creditText(item.reserve)), item.reserve, 'neutral');
            cell(row, FINANCE_BATTLE_COLUMNS[6], item.net_source || DASH);
            var status = RECONCILIATION_LABELS[item.reconciliation] || DASH;
            var statusNode = cell(row, FINANCE_BATTLE_COLUMNS[7], status, 'dss-recon dss-recon-' + (item.reconciliation || 'unavailable'));
            if (item.reconciliation === 'mismatch' && palette && palette.interface && palette.interface.negative) {
                statusNode.style.color = palette.interface.negative;   // both values kept; the disagreement is shown
            } else if (item.reconciliation === 'mismatch') {
                statusNode.className += ' dss-bad';
            }
            if (item.reconciliation === 'mismatch') {
                var nativeNet = 'Native ' + creditText(item.authoritative_net, true);
                var derivedNet = 'Derived ' + creditText(item.calculated_net, true);
                statusNode.title = nativeNet + ' · ' + derivedNet;
                add(statusNode, 'span', 'dss-fin-table-caption', nativeNet);
                add(statusNode, 'span', 'dss-fin-table-caption', derivedNet);
            }
        });
        pager(pagerBar, page, 'battles');
    }
    function financeBody(parent, value) {
        var s = value.summary || {}, vehicles = value.vehicles || {}, vehicleMetadata = Object.create(null);
        parent = add(parent, 'div', 'dss-finance');
        (vehicles.items || []).forEach(function (item) {
            if (item.vehicle && item.vehicle.vehicle_id) { vehicleMetadata[item.vehicle.vehicle_id] = item.vehicle; }
        });
        if (!s.battles) { emptyNote(parent, 'No battles in this period.'); }
        financeHeadline(parent, s);
        financeCoverage(parent, s);
        financeCounts(parent, s);
        financeReserve(parent, s);
        financeExpenses(parent, s);
        financeVehicles(parent, vehicles);
        financeBattles(parent, value.page || {total: 0, items: []}, vehicleMetadata);
    }

