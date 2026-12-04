"""Offline expected-value tables and battle-weighted rating formulas."""
from datetime import datetime
import hashlib
import math
import os
import re
import time

from ..data import models, storage

FIELDS = {
    'wn8': ('damage', 'frags', 'spots', 'defence', 'win_rate'),
    'wnx': ('damage', 'frags', 'spots', 'assist'),
}
SOURCE_FIELDS = {
    'wn8': ('IDNum', 'expDamage', 'expFrag', 'expSpot', 'expDef', 'expWinRate'),
    'wnx': ('tank_id', 'expected_damage', 'expected_frags', 'expected_spots',
            'expected_assistance'),
}
ACTUAL = {
    'wn8': ('damage_dealt', 'kills', 'spotted', 'defence_points'),
    'wnx': ('damage_dealt', 'kills', 'spotted'),
}
# WNX assistance input policies (Phase 9B). Each policy names the native stored fields it sums.
WNX_POLICIES = {
    'radio_track': ('assistance_spotting', 'assistance_tracking'),
    'radio_track_stun': ('assistance_spotting', 'assistance_tracking', 'assistance_stun'),
}
# Production policy (Phase 18.2). radio_track is OWNER-AUTHORIZED and evidence-supported: Wargaming's per-vehicle
# assistance is radio plus tracking, the native client's own total (damageAssisted) is radio plus tracking, and the
# unicum.gg implementation sums only radio and tracking. It is NOT confirmed by the Tomato.gg publisher, whose
# clarification is still pending. Stun, smoke and inspire assistance are excluded; they stay stored for other
# statistics. Setting this to None disables WNX again.
SELECTED_WNX_POLICY = 'radio_track'
WNX_POLICY_BASIS = 'owner_authorized_evidence_supported'
# Rounding by scope (Phase 9A): a single battle and a single vehicle use overall=False; a session or period
# aggregate uses overall=True. Callers pass the flag explicitly, so the scope is visible at each call site.
WNX_FORMULA_VERSION = 'sessionstats-wnx-internal-1'
WNX_DEFINITIONS = tuple(sorted(WNX_POLICIES)) + ('unspecified',)


def _expected(metric, row):
    if not isinstance(row, dict) or set(row) != set(FIELDS[metric]):
        raise ValueError('invalid expected-value fields')
    for key, value in row.items():
        minimum = 0 if key == 'assist' else 1e-12
        maximum = 100 if key == 'win_rate' else models.MAX_SAFE
        if type(value) not in models.INTEGER + (float,) or not minimum <= value <= maximum:
            raise ValueError('invalid expected ' + key)
    return row


def _date(value, field):
    value = models.label(value, field, 10)
    if not re.match(r'\A[0-9]{4}-[0-9]{2}-[0-9]{2}\Z', value):
        raise ValueError('invalid ' + field)
    datetime.strptime(value, '%Y-%m-%d')
    return value


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


class ExpectedCache(object):
    def __init__(self, root):
        self.directory = os.path.join(os.path.abspath(root), 'cache')

    def _path(self, metric):
        if metric not in ('wn8', 'wnx'):
            raise ValueError('unknown rating metric')
        return os.path.join(self.directory, metric + '_expected.json')

    def load(self, metric):
        return storage.read_json(self._path(metric), None,
                                 lambda doc: self._validate(metric, doc))

    def import_file(self, metric, filename, source=None, table_date=None,
                    version=None, imported_on=None, formula_version=None,
                    assistance_definition=None):
        """Import an existing local JSON file and replace the cache after validation.

        WNX tables also need formula_version and assistance_definition (Phase 9B): the dataset identity (version)
        is kept separate from the formula identity."""
        path = self._path(metric)
        with open(filename, 'rb') as stream:
            raw = stream.read()
        candidate = storage.decode(raw)
        if not isinstance(candidate, dict) or not isinstance(candidate.get('data'), list):
            raise ValueError('expected a JSON object with a data array')
        header = candidate.get('header', {})
        if not isinstance(header, dict):
            raise ValueError('invalid table header')
        version = version if version is not None else header.get('version')
        source = source if source is not None else header.get('url')
        table_date = table_date if table_date is not None else version
        table = {}
        seen = set()
        rejected = 0
        source_fields = SOURCE_FIELDS[metric]
        for row in candidate['data']:
            try:
                if not isinstance(row, dict):
                    raise ValueError('invalid source entry')
                key = models.identifier(row.get(source_fields[0]), 'vehicle_id')
            except ValueError:
                rejected += 1
                continue
            if key in seen:
                raise ValueError('duplicate expected vehicle ' + key)
            seen.add(key)
            try:
                payload = dict((field, row.get(name)) for field, name in
                               zip(FIELDS[metric], source_fields[1:]))
                table[key] = _expected(metric, payload)
            except ValueError:
                rejected += 1
        doc = {'schema_version': 1, 'metadata': {
            'metric': metric, 'source': source, 'table_date': table_date,
            'import_date': imported_on if imported_on is not None else
            time.strftime('%Y-%m-%d', time.gmtime()), 'version': version,
            'sha256': _hash(raw), 'table_sha256': _hash(storage.encode(table)),
            'valid_vehicles': len(table), 'rejected_entries': rejected,
        }, 'data': table}
        if metric == 'wnx':
            doc['metadata']['formula_version'] = formula_version
            doc['metadata']['assistance_definition'] = assistance_definition
            # Official rows may flag fallback averages (vehicle type or tier). They are kept and counted, never
            # replaced by defaults. meta.updated is a per-response timestamp, not a dataset revision.
            doc['metadata']['fallback_entries'] = sum(
                1 for row in candidate['data'] if isinstance(row, dict) and row.get('is_fallback') is True)
        self._validate(metric, doc)
        with storage.writer(path):
            storage.write_json(path, doc)
        return doc

    @staticmethod
    def _validate(metric, doc):
        if (not isinstance(doc, dict) or
                models.integer(doc.get('schema_version'), 'schema_version') != 1 or
                not isinstance(doc.get('metadata'), dict) or
                not isinstance(doc.get('data'), dict) or not doc['data']):
            raise ValueError('invalid or empty rating table')
        meta = doc['metadata']
        if meta.get('metric') != metric:
            raise ValueError('rating table metric mismatch')
        if metric == 'wnx':
            # Dataset identity (version) and formula identity are validated separately.
            models.label(meta.get('version'), 'dataset revision', 64)
            if meta.get('formula_version') is None:
                raise ValueError('missing formula_version')
            models.label(meta['formula_version'], 'formula_version', 64)
            if meta.get('assistance_definition') not in WNX_DEFINITIONS:
                raise ValueError('invalid assistance_definition')
            fallback = models.integer(meta.get('fallback_entries'), 'fallback_entries')
            if fallback > len(doc['data']):
                raise ValueError('fallback count exceeds entries')
        models.label(meta.get('source'), 'source', 512)
        _date(meta.get('table_date'), 'table_date')
        _date(meta.get('import_date'), 'import_date')
        if meta.get('version') is not None:
            models.label(meta['version'], 'version')
        for name in ('sha256', 'table_sha256'):
            if not re.match(r'\A[0-9a-f]{64}\Z', models.label(meta.get(name), name)):
                raise ValueError('invalid ' + name)
        models.integer(meta.get('rejected_entries'), 'rejected_entries')
        if models.integer(meta.get('valid_vehicles'), 'valid_vehicles') != len(doc['data']):
            raise ValueError('wrong table entry count')
        for key, row in doc['data'].items():
            models.identifier(key, 'vehicle_id')
            _expected(metric, row)
        if meta['table_sha256'] != _hash(storage.encode(doc['data'])):
            raise ValueError('rating table checksum mismatch')
        return doc


def _wn8(actual, expected):
    damage, frags, spots, defence, wins = [a / e for a, e in zip(actual, expected)]
    damage = max(0., (damage - .22) / .78)
    frags = max(0., min(damage + .2, (frags - .12) / .88))
    spots = max(0., min(damage + .1, (spots - .38) / .62))
    defence = max(0., min(damage + .1, (defence - .10) / .90))
    wins = max(0., min(1.8, (wins - .71) / .29))
    return (980 * damage + 210 * damage * frags + 155 * frags * spots +
            75 * defence * frags + 145 * wins)


def _wnx(actual, expected, overall):
    damage, frags, spots, assist = actual
    exp_damage, exp_frags, exp_spots, exp_assist = expected
    ratio = (damage + .67 * assist) / (exp_damage + .67 * exp_assist)
    damage = max(0., min(ratio - .22, (ratio - .22) / .78))
    frags = max(0., min(damage + .4, (frags / exp_frags - .12) / .88))
    spots = max(0., min(damage + .2, (spots / exp_spots - .38) / .62))
    raw = 750 * damage + 200 * frags + 50 * spots
    scaled = raw * (raw / 1000.) ** .45
    if overall:
        return int(_round_nonnegative(scaled * 1.65))
    return _round_nonnegative(scaled) * 1.65


def _round_nonnegative(value):
    # Adding .5 before flooring can move a large exactly represented odd integer.
    whole = math.floor(value)
    return float(whole + (value - whole >= .5))


def wnx_assistance(row, policy):
    """The WNX assistance input for one stored battle under a policy, or None when a required field is missing.

    A stored 0 is a real value. Missing fields are never treated as zero. The stored wnx_assistance field is
    not read: it is never written by any producer and has no defined meaning."""
    if policy not in WNX_POLICIES:
        raise ValueError('unknown WNX assistance policy')
    values = [row.get(field) for field in WNX_POLICIES[policy]]
    for value in values:
        # Missing or invalid (non-numeric, boolean, negative, non-finite) makes the battle ineligible.
        if value is None or isinstance(value, bool) or type(value) not in models.INTEGER + (float,):
            return None
        if not 0 <= value <= models.MAX_SAFE:
            return None
    return sum(values)


def _empty(records):
    return {'value': None, 'eligible_battles': 0, 'total_battles': len(records),
            'coverage': 0. if records else None}


def _calculate(metric, records, table, overall, policy):
    """Battle-weighted totals over eligible battles only, with explicit coverage.

    WN8 uses the WN8 inputs. WNX uses the given assistance policy; without a policy WNX has no eligible battles."""
    fields = FIELDS[metric]
    if metric == 'wnx' and policy is None:
        return _empty(records)
    actual = [0] * len(fields)
    expected = [0.] * len(fields)
    eligible = 0
    if table:
        for row in records:
            exp = table.get(row['vehicle_id'])
            if exp is None or row['battle_mode'] != 'random':
                continue
            values = [row[field] for field in ACTUAL[metric]]
            if None in values:
                continue
            if metric == 'wn8':
                values.append(int(row['result'] == 'victory'))
            else:
                assistance = wnx_assistance(row, policy)
                if assistance is None:
                    continue
                values.append(assistance)
            for index, field in enumerate(fields):
                actual[index] += values[index]
                reference = exp[field]
                expected[index] += reference / 100. if field == 'win_rate' else reference
            eligible += 1
    value = None
    if eligible:
        value = _wn8(actual, expected) if metric == 'wn8' else _wnx(actual, expected, overall)
    return {'value': value, 'eligible_battles': eligible, 'total_battles': len(records),
            'coverage': float(eligible) / len(records) if records else None}


def calculate(metric, records, table=None, overall=True):
    """Production entry point. WNX uses SELECTED_WNX_POLICY; with no policy (None) or no table it returns None
    with zero eligible battles. Callers choose the scope explicitly: overall=False for one battle or one vehicle,
    overall=True for a session or period aggregate. Aggregates are never an average of battle ratings."""
    policy = SELECTED_WNX_POLICY if metric == 'wnx' else None
    return _calculate(metric, records, table, overall, policy)


def calculate_with_policy(policy, records, table, overall=True):
    """Synthetic validation only. Not called by production code: it evaluates WNX under a named policy so tests
    can exercise both candidate definitions without enabling either one for real accounts."""
    return _calculate('wnx', records, table, overall, policy)


def wnx_table_for_policy(document, policy):
    """The expected-value table of a validated WNX dataset, only when its assistance definition and formula
    version match the requested policy and this engine. Raises ValueError otherwise."""
    if policy not in WNX_POLICIES:
        raise ValueError('unknown WNX assistance policy')
    meta = document['metadata']
    if meta.get('assistance_definition') != policy:
        raise ValueError('dataset assistance definition does not match the policy')
    if meta.get('formula_version') != WNX_FORMULA_VERSION:
        raise ValueError('dataset formula version is not supported by this engine')
    return document['data']
