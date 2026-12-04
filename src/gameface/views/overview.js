    // ---- Overview (Phase 14C). Headline cards first (battle results, win-rate ring, WN8 rating, WNX), then the grouped
    // statistics. Every value comes from Python; a missing value stays a dash and draws no chart.
    function resultBar(parent, s) {
        var bar = add(parent, 'div', 'dss-bar-track');
        [[s.victories, 'dss-seg-win', 'victory'], [s.draws, 'dss-seg-draw', 'draw'], [s.defeats, 'dss-seg-loss', 'defeat']].forEach(function (seg) {
            var part = add(bar, 'span', seg[1]);
            part.style.width = percentOf(seg[0], s.battles);
            if (palette && palette.results && palette.results[seg[2]]) { part.style.background = palette.results[seg[2]]; }
        });
    }
    function resultLegend(parent, s) {
        var legend = add(parent, 'div', 'dss-row dss-legend');
        [['victory', 'Victories', s.victories, 'stat-victory'], ['draw', 'Draws', s.draws, 'stat-draw'],
            ['defeat', 'Defeats', s.defeats, 'stat-defeat']].forEach(function (item) {
            var line = add(legend, 'span', resultClass(item[0]) + ' dss-legend-item', formatNumber(item[2]) + ' ' + item[1]);
            paintResult(line, item[0]);
            icon(line, item[3], 'dss-legend-ico');
        });
    }
    function overviewHeadline(parent, s, enhanced) {
        var wn8 = s.wn8 || {}, wnx = s.wnx || {}, classes = s.classes || {};
        var wn8Value = ratingValue(wn8), wnxValue = ratingValue(wnx);
        var row = add(parent, 'div', 'dss-row dss-stats dss-headline');
        var battles = heroCard(row, 'dss-hero-battles', 'Battles', formatNumber(s.battles), '', null, 'stat-battles');
        if (s.battles > 0) { resultBar(battles, s); resultLegend(battles, s); }
        var percent = s.win_rate;
        if (enhanced && (!finite(percent) || percent < 0 || percent > 100)) { percent = null; }
        var rate = heroCard(row, 'dss-hero-rate', 'Win rate', formatPercent(percent), '', classes.win_rate, 'stat-victory', true);
        var victoryColor = palette && palette.results ? palette.results.victory : null;
        if (enhanced) { overviewRing(rate, percent, victoryColor); }
        else { ring(rate, percent, victoryColor, 'Win rate'); }
        var rank = heroCard(row, 'dss-hero-wn8', 'WN8*', formatNumber(wn8Value),
            wn8Value === null && s.battles > 0 ? 'WN8 unavailable' : '', classes.wn8, 'stat-rating');
        add(rank, 'span', 'dss-accent');
        if (wn8Value !== null && classes.wn8 && classes.wn8.color) { rank.style.borderTopColor = classes.wn8.color; }   // classification colour from Python
        if (wn8Value !== null && classes.wn8 && classes.wn8.label) {
            paint(add(rank, 'span', 'dss-chip', classes.wn8.label), classes.wn8);
        }
        if (finite(wn8.eligible_battles) && finite(wn8.total_battles) && wn8.total_battles > 0) {
            add(rank, 'span', 'dss-hero-note', 'Based on ' + formatNumber(wn8.eligible_battles) + ' of ' +
                formatNumber(wn8.total_battles) + ' battles');
        }
        var other = heroCard(row, 'dss-hero-wnx', 'WNX', formatNumber(wnxValue), wnxValue === null ? 'WNX unavailable' : '',
            classes.wnx, 'stat-rating');
        if (wnxValue === null) { add(other, 'span', 'dss-hero-note', 'Not available'); }
        return row;
    }
    function overviewBody(parent, s, enhanced) {
        if (enhanced) { parent = add(parent, 'div', 'dss-overview'); }
        var classes = s.classes || {};
        if (s.battles === 0) { emptyNote(parent, 'No battles in this period.'); }
        overviewHeadline(parent, s, enhanced);
        sectionTitle(parent, 'Damage');
        statRow(parent, [
            ['Total damage dealt', formatNumber(s.damage_dealt), '', null, undefined, 'stat-damage', 'damage'],
            ['Total damage received', formatNumber(s.damage_received), '', null, undefined, 'stat-received'],
            ['Average damage', formatNumber(s.average_damage_dealt), '', null, undefined, 'stat-damage', 'damage'],
            ['Damage ratio', formatDecimal(s.damage_ratio), '', classes.damage_ratio, undefined, 'stat-ratio']
        ], enhanced);
        compareBar(parent, s.damage_dealt, s.damage_received);
        sectionTitle(parent, 'Support and frags');
        statRow(parent, [
            ['Assistance', formatNumber(s.assistance_total), '', null, undefined, 'stat-assistance', 'assistance'],
            ['Combined damage', formatNumber(s.combined_damage), '', null, undefined, 'stat-damage'],
            ['Frags', formatNumber(s.kills), '', null, undefined, 'stat-frags'],
            ['Average frags', formatDecimal(s.average_kills), '', null, undefined, 'stat-frags']
        ], enhanced);
        sectionTitle(parent, 'Detection and survival');
        statRow(parent, [
            ['Detected', formatNumber(s.spotted), '', null, undefined, 'stat-spotting'],
            ['Average detected', formatDecimal(s.average_spotted), '', null, undefined, 'stat-spotting'],
            ['Survival rate', formatPercent(s.survival_rate), '', null, s.survival_rate, 'stat-survival'],
            ['Kill/death', formatDecimal(s.kill_death_ratio), '', classes.kill_death_ratio, undefined, 'stat-frags']
        ], enhanced);
        sectionTitle(parent, 'Accuracy and experience');
        statRow(parent, [
            ['Hit rate', formatPercent(s.hit_rate), '', null, s.hit_rate, 'stat-accuracy'],
            ['Penetration rate', formatPercent(s.penetration_rate), '', null, s.penetration_rate, 'stat-penetration'],
            ['Base XP', formatNumber(s.base_xp), '', null, undefined, 'stat-xp', 'xp'],
            ['Average base XP', formatNumber(s.average_base_xp), '', null, undefined, 'stat-xp', 'xp']
        ], enhanced);
    }
