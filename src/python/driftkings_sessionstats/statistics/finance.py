"""Financial engine: per-battle derivation, reconciliation and matched aggregation (Phase 10B).

Pure functions over normalized battle rows. Values are integer credits. None means unknown; a numeric zero is a
measured zero. Net is signed. Expenses are non-negative magnitudes. Reserve is informational and never part of net.

Provenance: 'native' when the stored authoritative net_credits is present, 'derived' when net is computed from gross
and all three expenses, None when neither is available. Nothing is inferred for a missing component."""
from ..data import models

EXPENSES = (('repair', 'repair_cost'), ('ammunition', 'ammunition_cost'), ('consumables', 'consumables_cost'))
RECONCILIATION = ('match', 'mismatch', 'native_only', 'derived_only', 'unavailable')
MAX_VEHICLES = 20


def _integer(value, field):
    if value is None:
        return None
    if type(value) not in models.INTEGER or abs(value) > models.MAX_SAFE:
        raise ValueError('invalid ' + field)
    return value


def expense(value, field):
    """A verified expense as a non-negative magnitude. Native additional records carry expenses as negative
    contributions, so a negative value is normalized to its magnitude. None stays unknown."""
    value = _integer(value, field)
    return None if value is None else abs(value)


def battle_finance(row):
    """Financial view of one normalized battle row. Raises ValueError for invalid numeric types or booleans."""
    gross = _integer(row.get('gross_credits'), 'gross_credits')
    authoritative = _integer(row.get('net_credits'), 'net_credits')
    reserve = _integer(row.get('reserve_credits'), 'reserve_credits')
    if reserve is not None and reserve < 0:
        raise ValueError('invalid reserve_credits')
    expenses = dict((name, expense(row.get(field), field)) for name, field in EXPENSES)
    known_expenses = all(value is not None for value in expenses.values())
    total_expenses = sum(expenses.values()) if known_expenses else None
    calculated = gross - total_expenses if gross is not None and known_expenses else None
    if authoritative is not None:
        effective, source = authoritative, 'native'
    elif calculated is not None:
        effective, source = calculated, 'derived'
    else:
        effective, source = None, None
    if authoritative is not None and calculated is not None:
        reconciliation = 'match' if authoritative == calculated else 'mismatch'
    elif authoritative is not None:
        reconciliation = 'native_only'
    elif calculated is not None:
        reconciliation = 'derived_only'
    else:
        reconciliation = 'unavailable'
    return {'gross': gross, 'expenses': expenses, 'total_expenses': total_expenses,
            'calculated_net': calculated, 'authoritative_net': authoritative,
            'effective_net': effective, 'net_source': source, 'reconciliation': reconciliation,
            'reserve': reserve, 'complete': gross is not None and known_expenses}


def battle_details(row):
    """Bounded per-battle financial details for the response contract."""
    view = battle_finance(row)
    return {'arena_id': row['arena_id'], 'vehicle_id': row['vehicle_id'],
            'battle_started_at': row['battle_started_at'], 'result': row['result'],
            'gross': view['gross'], 'repair': view['expenses']['repair'],
            'ammunition': view['expenses']['ammunition'], 'consumables': view['expenses']['consumables'],
            'total_expenses': view['total_expenses'], 'calculated_net': view['calculated_net'],
            'authoritative_net': view['authoritative_net'], 'effective_net': view['effective_net'],
            'net_source': view['net_source'], 'reconciliation': view['reconciliation'],
            'reserve': view['reserve']}


def _div_round(total, count):
    """Integer average, rounded half away from zero, so the stored arithmetic stays in whole credits."""
    quotient = (2 * abs(total) + count) // (2 * count)
    return quotient if total >= 0 else -quotient


def _metric(total, eligible, battles):
    return {'value': total if eligible else None, 'eligible_battles': eligible,
            'total_battles': battles, 'coverage': float(eligible) / battles if battles else None}


def summarize(rows):
    """Session or vehicle summary. Independent metrics use their own populations; matched metrics use only battles
    with gross and all three expenses known, so gross, expenses and net are comparable."""
    views = [battle_finance(row) for row in rows]
    count = len(views)
    summary = {'battles': count, 'gross': None, 'expenses': {}, 'net': None, 'reserve': None,
               'profitable_battles': 0, 'loss_battles': 0, 'break_even_battles': 0,
               'average_net': None, 'reconciliation': dict((status, 0) for status in RECONCILIATION),
               'net_source': {'native': 0, 'derived': 0}, 'matched': None}
    gross = [view['gross'] for view in views if view['gross'] is not None]
    summary['gross'] = _metric(sum(gross), len(gross), count)
    for name, _ in EXPENSES:
        values = [view['expenses'][name] for view in views if view['expenses'][name] is not None]
        summary['expenses'][name] = _metric(sum(values), len(values), count)
    reserves = [view['reserve'] for view in views if view['reserve'] is not None]
    summary['reserve'] = _metric(sum(reserves), len(reserves), count)  # informational, never in net
    nets = [view['effective_net'] for view in views if view['effective_net'] is not None]
    summary['net'] = _metric(sum(nets), len(nets), count)
    for net in nets:
        if net > 0:
            summary['profitable_battles'] += 1
        elif net < 0:
            summary['loss_battles'] += 1
        else:
            summary['break_even_battles'] += 1
    if nets:
        summary['average_net'] = _div_round(sum(nets), len(nets))
    for view in views:
        summary['reconciliation'][view['reconciliation']] += 1
        if view['net_source'] is not None:
            summary['net_source'][view['net_source']] += 1
    matched = [view for view in views if view['complete']]
    summary['matched'] = {'battles': len(matched), 'coverage': float(len(matched)) / count if count else None,
                          'gross': None, 'expenses': None, 'total_expenses': None, 'net': None,
                          'average_net': None}
    if matched:
        matched_expenses = dict((name, sum(view['expenses'][name] for view in matched)) for name, _ in EXPENSES)
        matched_net = sum(view['effective_net'] for view in matched)
        summary['matched'].update({
            'gross': sum(view['gross'] for view in matched),
            'expenses': matched_expenses,
            'total_expenses': sum(matched_expenses.values()),
            'net': matched_net,
            'average_net': _div_round(matched_net, len(matched)),
        })
    return summary


def by_vehicle(rows):
    """[(vehicle_id, summary)] ordered by battles (descending) then vehicle_id. Vehicles are never merged."""
    grouped = {}
    for row in rows:
        grouped.setdefault(row['vehicle_id'], []).append(row)
    items = [(key, summarize(group)) for key, group in grouped.items()]
    items.sort(key=lambda item: (-item[1]['battles'], item[0]))
    return items
