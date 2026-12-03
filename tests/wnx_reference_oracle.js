'use strict';
// Test-only WNX oracle. Reads the synthetic vector document on stdin and prints the official expressions
// (Tomato.gg WNX implementation, as supplied in Phase 9C) evaluated in JavaScript. It is not a production
// dependency: the mod never runs Node, and the Python test is skipped when Node is not installed.

function calcSingle(damage, kills, spotted, assist, expected) {
    const combinedDamage = damage + assist * 0.67;
    const combinedExpectedDamage = expected.damage + expected.assist * 0.67;
    const rDAMAGE = combinedDamage / combinedExpectedDamage;
    const rFRAGS = kills / expected.frags;
    const rSPOTS = spotted / expected.spots;
    const rDAMAGEc = Math.max(0, Math.min(rDAMAGE - 0.22, (rDAMAGE - 0.22) / 0.78));
    const rFRAGSc = Math.max(0, Math.min(rDAMAGEc + 0.4, (rFRAGS - 0.12) / 0.88));
    const rSPOTSc = Math.max(0, Math.min(rDAMAGEc + 0.2, (rSPOTS - 0.38) / 0.62));
    const rawWnx = 750 * rDAMAGEc + 200 * rFRAGSc + 50 * rSPOTSc;
    return { raw: rawWnx, scaled: rawWnx * (rawWnx / 1000) ** 0.45 };
}

function single(damage, kills, spotted, assist, expected) {
    const v = calcSingle(damage, kills, spotted, assist, expected);
    return Math.round(v.scaled) * 1.65;   // official single-tank rounding; fractional result kept
}

function overall(battles, table) {
    const total = { damage: 0, kills: 0, spotted: 0, assist: 0 };
    const exp = { damage: 0, frags: 0, spots: 0, assist: 0 };
    for (const b of battles) {
        const e = table[b.vehicle];
        if (!e) continue;               // skipped: no expected values
        total.damage += b.damage;
        total.kills += b.kills;
        total.spotted += b.spotted;
        total.assist += b.assist;
        exp.damage += e.damage;
        exp.frags += e.frags;
        exp.spots += e.spots;
        exp.assist += e.assist;
    }
    const v = calcSingle(total.damage, total.kills, total.spotted, total.assist,
        { damage: exp.damage, frags: exp.frags, spots: exp.spots, assist: exp.assist });
    return Math.round(v.raw * (v.raw / 1000) ** 0.45 * 1.65);
}

let input = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (chunk) => { input += chunk; });
process.stdin.on('end', () => {
    const doc = JSON.parse(input);
    const out = { single: [], overall: [] };
    for (const row of doc.single) {
        const e = doc.table[row.vehicle];
        out.single.push(e ? single(row.damage, row.kills, row.spotted, row.assist, e) : null);
    }
    for (const group of doc.overall) {
        out.overall.push(overall(group.battles, doc.table));
    }
    process.stdout.write(JSON.stringify(out));
});
