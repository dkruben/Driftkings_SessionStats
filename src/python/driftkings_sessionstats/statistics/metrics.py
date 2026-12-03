"""Aggregations shared by overall, vehicle and individual battle views."""
from ..data import models
from . import ratings


def _coverage(eligible, total):
    return {'eligible_battles': eligible, 'total_battles': total,
            'coverage': float(eligible) / total if total else None}


def aggregate(records, tables=None, overall=True):
    tables = tables or {}
    count = len(records)
    outcomes = dict((key, 0) for key in models.RESULTS)
    for row in records:
        outcomes[row['result']] += 1
    summary = {'battles': count, 'coverage': {}}
    for result, quantity, rate in [('victory', 'victories', 'win_rate'),
                                   ('draw', 'draws', 'draw_rate'),
                                   ('defeat', 'defeats', 'defeat_rate')]:
        summary[quantity] = outcomes[result]
        summary[rate] = 100. * outcomes[result] / count if count else None

    def put(name, value, eligible):
        summary[name] = value
        summary['coverage'][name] = _coverage(eligible, count)

    def totals(fields):
        sums, eligible = [0] * len(fields), 0
        for row in records:
            values = [row[field] for field in fields]
            if None in values:
                continue
            for index, value in enumerate(values):
                sums[index] += value
            eligible += 1
        return sums, eligible

    for field in ('damage_dealt', 'damage_received', 'assistance_total', 'kills',
                  'base_xp', 'spotted', 'defence_points', 'battle_duration',
                  'lifetime') + models.ECONOMY:
        sums, eligible = totals((field,))
        if field in models.ECONOMY and not eligible:
            continue
        put(field, sums[0] if eligible else None, eligible)
        if field not in models.ECONOMY:
            put('average_' + field, float(sums[0]) / eligible if eligible else None, eligible)

    for metric, numerator, denominator, scale in [
            ('damage_ratio', 'damage_dealt', 'damage_received', 1.),
            ('kill_death_ratio', 'kills', 'deaths', 1.),
            ('hit_rate', 'hits', 'shots', 100.),
            ('penetration_rate', 'penetrations', 'hits', 100.)]:
        sums, eligible = totals((numerator, denominator))
        put(metric, scale * sums[0] / sums[1] if sums[1] else None, eligible)

    sums, eligible = totals(('survived',))
    put('survival_rate', 100. * sums[0] / eligible if eligible else None, eligible)
    sums, eligible = totals(('damage_dealt', 'assistance_total'))
    put('combined_damage', sum(sums) if eligible else None, eligible)
    for metric in ('wn8', 'wnx'):
        summary[metric] = ratings.calculate(metric, records, tables.get(metric), overall)
    return summary


def by_vehicle(records, tables=None):
    grouped = {}
    for row in records:
        grouped.setdefault(row['vehicle_id'], []).append(row)
    return dict((key, aggregate(rows, tables, overall=False))
                for key, rows in grouped.items())
