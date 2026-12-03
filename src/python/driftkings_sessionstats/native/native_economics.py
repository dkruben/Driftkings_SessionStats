"""Native Economic Adapter. Read-only extraction of the processed financial representation.

The native battle-results composer builds this representation before onResultPosted; the SessionStats collector
receives the same reusable object. Nothing here decodes the replay, emits events, instantiates presenters, initialises
configuration or mutates native objects.

Source basis (wot-src-NA 2.4.2.5545 and wot-src-EU 2.4.2.5544; the economic modules used here are identical in both
snapshots; installed-build identity is NOT established by this module and must be validated at runtime):

- reusable/personal.py: hasAnyPremium, isPremium, isPremiumPlus, isPremiumVIP, isWotPlus, getMoneyRecords.
- reusable/economics_records.py: getMoneyRecords. Element 0 is the base (Standard) record; element 1 is the premium
  record selected by the premium mask (PLUS when the mask is NONE or includes VIP|PLUS, otherwise BASIC); elements 4 and
  5 are WoT Plus hypothetical comparisons and are never read here. Element 3 holds the additional records (expenses
  stored as negative contributions; piggyBank).
- pbs_helpers/economics.py: getTotalCreditsToShow: the premium record when hasAnyPremium, else the base record.
- presenters/packers/economics/credits_records.py: INTERMEDIATE_TOTAL_CREDITS (gross: credits, originalCreditsToDraw,
  originalCreditsToDrawSquad) and TOTAL_CREDITS (net: the same gross plus autoRepairCost, autoLoadCredits,
  autoEquipCredits from the additional records).
- presenters/packers/economics/value_extractors.py: WoT Plus variants apply only to hypothetical totals. The applied
  total is the premium record when hasAnyPremium, otherwise the base record.
- reusable/records.py: ResultRecord.getRecord returns 0 for an absent name, so absence is not observable through the
  accessor. Presence is read from child storage (_records of RawRecords and ReplayRecords). RecordsIterator keeps its
  children in _seq.

Value types (Phase 12E). Only the squad coefficient can be a float by construction: economics_records.py line 115 builds
its diff as squad * factor * -1, where the factor is a float (records.py FactorReplayRecord.getFactor, line 81), and
CoefficientReplayRecord.getRecord returns that diff unchanged (records.py 87-88). A solo battle therefore yields -0.0.
Every other gross and expense field is an integer by construction (credits and originalCreditsToDraw from the replay,
expenses from integer server costs), so those fields stay strict.

Missing is never zero: a value is reported only when its presence is established. Failures return None for the affected
fields, keep the applied variant that was determined, and never raise into the collector.
"""
import math

from ..data import models

GROSS_NAMES = ('credits', 'originalCreditsToDraw', 'originalCreditsToDrawSquad')
EXPENSE_FIELDS = (('repair_cost', 'autoRepairCost'),
                  ('ammunition_cost', 'autoLoadCredits'),
                  ('consumables_cost', 'autoEquipCredits'))
EXPENSE_NAMES = tuple(name for _, name in EXPENSE_FIELDS)
PREMIUM_FLAGS = ('hasAnyPremium', 'isPremium', 'isPremiumPlus', 'isPremiumVIP')
# Fields whose native representation may be a float (see the module docstring). Every other field is strict.
INTEGRAL_FLOAT_FIELDS = frozenset(('originalCreditsToDrawSquad',))


class Unavailable(Exception):
    """An established-path precondition is not met. The reason is reported, the values are withheld."""

    def __init__(self, reason):
        super(Unavailable, self).__init__(reason)
        self.reason = reason


def _native_value(value, reason, integral_float=False):
    """A native credit value as an integer. Booleans, strings, NaN, infinities and fractional floats are rejected.
    A finite, mathematically integral float is accepted only where the field allows it, and is normalized to int
    (so -0.0 becomes 0). Range is the same integer range as before."""
    if type(value) in models.INTEGER:
        number = value
    elif integral_float and type(value) is float:
        if math.isnan(value) or math.isinf(value) or value != int(value):
            raise Unavailable(reason)
        number = int(value)
    else:
        raise Unavailable(reason)
    if abs(number) > models.MAX_SAFE:
        raise Unavailable(reason)
    return number


def _leaves(element):
    seq = getattr(element, '_seq', None)
    if seq is not None:
        return list(seq)
    return [element]


def _present(element, names):
    """Presence per name from native child storage. Raises Unavailable when storage cannot be inspected."""
    stored = []
    for leaf in _leaves(element):
        records = getattr(leaf, '_records', None)
        if type(records) is not dict:
            raise Unavailable('presence_unknown')
        stored.append(records)
    return dict((name, any(name in records for records in stored)) for name in names)


def _stored_total(element, names):
    """Sum of the stored values of the named fields, validated one by one before the sum. Same semantics as the native
    getRecord sum over the children, but with each stored value checked first, so that a boolean or an unexpected float
    cannot pass as an integer."""
    total = 0
    for leaf in _leaves(element):
        records = getattr(leaf, '_records', None)
        if type(records) is not dict:
            raise Unavailable('presence_unknown')
        for name in names:
            if name in records:
                item = records[name]
                value = item.getRecord() if hasattr(item, 'getRecord') else item
                try:
                    total += _native_value(value, 'malformed_value', name in INTEGRAL_FLOAT_FIELDS)
                except Unavailable:
                    raise Unavailable('malformed_value:%s' % name)
    return total


def _flags(personal):
    values = {}
    for name in PREMIUM_FLAGS:
        value = getattr(personal, name)
        if type(value) is not bool:
            raise Unavailable('premium_flag_type')
        values[name] = value
    return values


def _variant(flags):
    if not flags['hasAnyPremium']:
        return 'standard'
    plus = flags['isPremiumPlus'] or flags['isPremiumVIP']
    if plus and flags['isPremium']:
        raise Unavailable('ambiguous_premium_variant')
    if plus:
        return 'premium_plus'
    if flags['isPremium']:
        return 'premium_basic'
    raise Unavailable('missing_premium_variant')


def _money_tuple(personal):
    records = next(iter(personal.getMoneyRecords()), None)
    if records is None:
        raise Unavailable('missing_native_records')
    if type(records) is not tuple or len(records) != 6:
        raise Unavailable('unexpected_tuple')
    return records


def _withheld(result, reason):
    """The values are withheld; the determined variant and WoT Plus flag are kept for provenance."""
    return dict(result, status='unavailable', reason=reason, gross_credits=None, net_credits=None,
                repair_cost=None, ammunition_cost=None, consumables_cost=None)


def extract(reusable):
    """Applied financial values for one battle. Never raises. Returns a dict; values are None unless established."""
    result = {'status': 'unavailable', 'reason': None, 'variant': None, 'wot_plus': None,
              'gross_credits': None, 'net_credits': None,
              'repair_cost': None, 'ammunition_cost': None, 'consumables_cost': None}
    try:
        personal = reusable.personal
        wot_plus = personal.isWotPlus
        if type(wot_plus) is not bool:
            raise Unavailable('wot_plus_flag_type')
        variant = _variant(_flags(personal))
        # Recorded as soon as the applied variant is known, so a later failure still reports it.
        result.update({'variant': variant, 'wot_plus': wot_plus})
        base, premium, _gold, additional, _base_wot, _premium_wot = _money_tuple(personal)
        applied = base if variant == 'standard' else premium
        if not all(_present(applied, GROSS_NAMES).values()):
            raise Unavailable('gross_record_absent')
        gross = _stored_total(applied, GROSS_NAMES)
        if gross < 0:
            raise Unavailable('gross_negative')
        presence = _present(additional, EXPENSE_NAMES)
        expenses = {}
        for field, name in EXPENSE_FIELDS:
            if presence[name]:
                stored = _stored_total(additional, (name,))
                if stored > 0:
                    raise Unavailable('expense_sign')
                expenses[field] = -stored
            else:
                expenses[field] = None
        result.update({'gross_credits': gross})
        result.update(expenses)
        if all(presence.values()):
            # Same expression as the native TOTAL_CREDITS: gross terms plus the (negative) additional expenses.
            result['net_credits'] = gross - sum(expenses[field] for field, _ in EXPENSE_FIELDS)
            result['status'] = 'ok'
        else:
            result['reason'] = 'expense_absent'
            result['status'] = 'partial'
    except Unavailable as error:
        result = _withheld(result, error.reason)
    except Exception:
        result = _withheld(result, 'accessor_failure')
    return result


def enrich(row, reusable):
    """Fill null gross and expense fields of one normalized row from the applied native representation.

    Returns (row, outcome). Never raises. Existing non-null values are never overwritten. When a non-null raw expense
    disagrees with the native expense, the gross is withheld (not stored) and the outcome is 'expense_mismatch': a
    derived financial result is never produced from conflicting expense sources. A row whose arena does not match the
    reusable object is returned unchanged.

    The native-equivalent net is NOT written. It is a SessionStats evaluation of the native TOTAL expression over the
    native records; Finance derives net from the stored gross and expenses (source 'derived')."""
    try:
        if models.identifier(reusable.arenaUniqueID, 'arena_id') != row['arena_id']:
            return row, 'provenance_mismatch'
        native = extract(reusable)
        updated = dict(row)
        mismatch = False
        for field, _ in EXPENSE_FIELDS:
            if native[field] is None:
                continue
            if updated.get(field) is None:
                updated[field] = native[field]
            elif updated[field] != native[field]:
                mismatch = True
        if not mismatch and updated.get('gross_credits') is None and native['gross_credits'] is not None:
            updated['gross_credits'] = native['gross_credits']
        status = 'expense_mismatch' if mismatch else native['status']
        # Compact observability token for the existing log line: no native objects, no values, no replay.
        outcome = '%s variant=%s reason=%s' % (status, native['variant'], native['reason'])
        return models.battle(updated), outcome
    except Exception:
        return row, 'failed'
