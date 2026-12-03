    function overviewBody(parent, s) {
        var wn8 = s.wn8 || {}, wnx = s.wnx || {}, classes = s.classes || {};
        if (s.battles === 0) { emptyNote(parent, 'No battles in this period.'); }
        var wn8Value = ratingValue(wn8), wnxValue = ratingValue(wnx);
        statRow(parent, [
            ['Battles', formatNumber(s.battles)],
            ['Win rate', formatPercent(s.win_rate), '', classes.win_rate, s.win_rate],
            ['WN8*', formatNumber(wn8Value), wn8Value === null && s.battles > 0 ? 'WN8 unavailable' : '', classes.wn8],
            ['WNX', formatNumber(wnxValue), wnxValue === null ? 'WNX unavailable' : '', classes.wnx]
        ], true);
        var legend = add(parent, 'div', 'dss-row dss-legend');
        paintResult(add(legend, 'span', resultClass('victory'), formatNumber(s.victories) + ' Victories'), 'victory');
        paintResult(add(legend, 'span', resultClass('draw'), formatNumber(s.draws) + ' Draws'), 'draw');
        paintResult(add(legend, 'span', resultClass('defeat'), formatNumber(s.defeats) + ' Defeats'), 'defeat');
        var bar = add(parent, 'div', 'dss-bar-track');
        [[s.victories, 'dss-seg-win', 'victory'], [s.draws, 'dss-seg-draw', 'draw'], [s.defeats, 'dss-seg-loss', 'defeat']].forEach(function (seg) {
            var part = add(bar, 'span', seg[1]);
            part.style.width = percentOf(seg[0], s.battles);
            if (palette && palette.results && palette.results[seg[2]]) { part.style.background = palette.results[seg[2]]; }
        });
        sectionTitle(parent, 'Damage');
        statRow(parent, [
            ['Total damage dealt', formatNumber(s.damage_dealt)],
            ['Total damage received', formatNumber(s.damage_received)],
            ['Average damage', formatNumber(s.average_damage_dealt)],
            ['Damage ratio', formatDecimal(s.damage_ratio), '', classes.damage_ratio]
        ]);
        compareBar(parent, s.damage_dealt, s.damage_received);
        sectionTitle(parent, 'Support and frags');
        statRow(parent, [
            ['Assistance', formatNumber(s.assistance_total)],
            ['Combined damage', formatNumber(s.combined_damage)],
            ['Frags', formatNumber(s.kills)],
            ['Average frags', formatDecimal(s.average_kills)]
        ]);
        sectionTitle(parent, 'Detection and survival');
        statRow(parent, [
            ['Detected', formatNumber(s.spotted)],
            ['Average detected', formatDecimal(s.average_spotted)],
            ['Survival rate', formatPercent(s.survival_rate), '', null, s.survival_rate],
            ['Kill/death', formatDecimal(s.kill_death_ratio), '', classes.kill_death_ratio]
        ]);
        sectionTitle(parent, 'Accuracy and experience');
        statRow(parent, [
            ['Hit rate', formatPercent(s.hit_rate), '', null, s.hit_rate],
            ['Penetration rate', formatPercent(s.penetration_rate), '', null, s.penetration_rate],
            ['Base XP', formatNumber(s.base_xp)],
            ['Average base XP', formatNumber(s.average_base_xp)]
        ]);
    }
