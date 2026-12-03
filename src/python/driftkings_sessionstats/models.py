"""Validation and normalization at the result ingestion boundary."""
import json
import math
import re

try:
    INTEGER = (int, long)
    TEXT = (basestring,)
    UNICODE = unicode
except NameError:
    INTEGER = (int,)
    TEXT = (str,)
    UNICODE = str

SCHEMA_VERSION = 1
MAX_SAFE = 2 ** 53 - 1
REALMS = ('EU', 'NA', 'ASIA', 'CT')
RESULTS = ('victory', 'draw', 'defeat')
ECONOMY = ('gross_credits', 'net_credits', 'repair_cost', 'ammunition_cost',
           'consumables_cost', 'total_xp', 'free_xp')
COUNTERS = ('deaths', 'damage_dealt', 'damage_received', 'assistance_spotting',
            'assistance_tracking', 'assistance_stun', 'assistance_total', 'kills',
            'spotted', 'defence_points', 'capture_points', 'shots', 'hits',
            'penetrations', 'base_xp') + ECONOMY
REQUIRED = ('schema_version', 'arena_id', 'account_id', 'realm', 'vehicle_id',
            'battle_mode', 'battle_started_at', 'result_received_at', 'result')
OPTIONAL = COUNTERS + ('map_id', 'map_name', 'battle_ended_at', 'battle_duration',
                       'lifetime', 'survived', 'wnx_assistance', 'reserve_credits')
FIELDS = frozenset(REQUIRED + OPTIONAL)
REQUIRED_FIELDS = frozenset(REQUIRED)
OPTIONAL_DEFAULTS = dict.fromkeys(OPTIONAL)
DECIMAL_ID = re.compile(r'\A[1-9][0-9]{0,19}\Z')
BATTLE_MODE = re.compile(r'\A[a-z][a-z0-9_]{0,31}\Z')
INVALID_LABEL = re.compile(
    u'[\x00-\x1f\x7f]|[\ud800-\udbff](?![\udc00-\udfff])|'
    u'(?<![\ud800-\udbff])[\udc00-\udfff]')
IMMUTABLE = ('realm', 'account_id', 'arena_id', 'vehicle_id', 'battle_mode',
             'battle_started_at', 'schema_version')


def integer(value, field, low=0, high=MAX_SAFE):
    if type(value) not in INTEGER or not low <= value <= high:
        raise ValueError('invalid ' + field)
    return value


def identifier(value, field):
    if type(value) in INTEGER:
        value = str(value)
    if not isinstance(value, TEXT) or not DECIMAL_ID.match(value):
        raise ValueError('invalid ' + field)
    if int(value) > 2 ** 64 - 1:
        raise ValueError('invalid ' + field)
    return value


def realm_id(value):
    if not isinstance(value, TEXT) or value not in REALMS:
        raise ValueError('invalid realm')
    return value


def time_value(value, field='timestamp'):
    if type(value) not in INTEGER + (float,) or not 0 <= value <= 253402300799:
        raise ValueError('invalid ' + field)
    return value


def label(value, field, limit=128):
    if not isinstance(value, TEXT) or not value.strip() or len(value) > limit:
        raise ValueError('invalid ' + field)
    try:
        value = value if isinstance(value, UNICODE) else value.decode('utf-8')
        value.encode('utf-8')
    except UnicodeError:
        raise ValueError('invalid ' + field)
    if INVALID_LABEL.search(value):
        raise ValueError('invalid ' + field)
    return value


def battle(data):
    """Return a detached, complete normalized record, or raise ValueError."""
    if not isinstance(data, dict):
        raise ValueError('invalid battle fields')
    keys = set(data)
    if not REQUIRED_FIELDS <= keys <= FIELDS:
        raise ValueError('invalid battle fields')
    if integer(data['schema_version'], 'schema_version') != SCHEMA_VERSION:
        raise ValueError('unsupported battle schema')
    out = OPTIONAL_DEFAULTS.copy()
    out.update(data)
    for field in ('arena_id', 'account_id', 'vehicle_id', 'map_id'):
        if field != 'map_id' or out[field] is not None:
            out[field] = identifier(out[field], field)
    out['realm'] = realm_id(out['realm'])
    if not isinstance(out['battle_mode'], TEXT) or not BATTLE_MODE.match(out['battle_mode']):
        raise ValueError('invalid battle_mode')
    if out['result'] not in RESULTS:
        raise ValueError('invalid result')
    if out['map_name'] is not None:
        out['map_name'] = label(out['map_name'], 'map_name')
    for field in COUNTERS + ('wnx_assistance', 'reserve_credits'):
        if out[field] is not None:
            integer(out[field], field, -MAX_SAFE if field == 'net_credits' else 0)
    if out['survived'] is not None and type(out['survived']) is not bool:
        raise ValueError('invalid survived')
    for field in ('battle_started_at', 'result_received_at', 'battle_ended_at',
                  'battle_duration', 'lifetime'):
        if field in REQUIRED or out[field] is not None:
            time_value(out[field], field)
    start, end, received = (out[key] for key in (
        'battle_started_at', 'battle_ended_at', 'result_received_at'))
    if received < start or (end is not None and not start <= end <= received):
        raise ValueError('inconsistent battle chronology')
    return out


# ---- migration-compatible validation (Phase 8A.2) -------------------------------------------------------
# Native ingestion stays strict: battle() rejects any field it does not know. Historical records from a Schema 1
# file may carry extra JSON fields. battle_legacy() validates every known field exactly as battle() does and keeps
# structurally valid unknown fields unchanged. It is used for migration and legacy reads, never for new results.
UNKNOWN_NAME = re.compile(r'\A[A-Za-z_][A-Za-z0-9_]{0,63}\Z')
NESTED_KEY = re.compile(r'\A[^\x00-\x1f\x7f]{1,64}\Z')
UNKNOWN_BUDGET = 8192          # bytes of JSON text for all unknown fields of one record
UNKNOWN_DEPTH = 6
UNKNOWN_ITEMS = 64
UNKNOWN_TEXT = 1024


def _json_value(value, depth=0):
    """Detached copy of a JSON-compatible value. Raises ValueError for unsafe or unsupported data."""
    if value is None or type(value) is bool:
        return value
    if type(value) in INTEGER:
        return integer(value, 'unknown field value', -MAX_SAFE, MAX_SAFE)
    if type(value) is float:
        if math.isnan(value) or math.isinf(value):
            raise ValueError('invalid unknown field value')
        return value
    if isinstance(value, TEXT):
        if len(value) > UNKNOWN_TEXT:
            raise ValueError('unknown field text too long')
        text = value if isinstance(value, UNICODE) else value.decode('utf-8')
        if INVALID_LABEL.search(text):
            raise ValueError('unsafe unknown field text')
        return value
    if type(value) is list:
        if depth >= UNKNOWN_DEPTH or len(value) > UNKNOWN_ITEMS:
            raise ValueError('unknown field structure too deep or large')
        return [_json_value(item, depth + 1) for item in value]
    if type(value) is dict:
        if depth >= UNKNOWN_DEPTH or len(value) > UNKNOWN_ITEMS:
            raise ValueError('unknown field structure too deep or large')
        out = {}
        for key, item in value.items():
            if not isinstance(key, TEXT) or not NESTED_KEY.match(key):
                raise ValueError('unsafe unknown field key')
            out[key] = _json_value(item, depth + 1)
        return out
    raise ValueError('unsupported unknown field value')


def battle_legacy(data):
    """Migration-compatible normalization: strict known fields, preserved structurally valid unknown fields."""
    if not isinstance(data, dict):
        raise ValueError('invalid battle fields')
    known = dict((key, value) for key, value in data.items() if key in FIELDS)
    unknown = dict((key, value) for key, value in data.items() if key not in FIELDS)
    row = battle(known)
    budget = 0
    for key in sorted(unknown):
        if not isinstance(key, TEXT) or not UNKNOWN_NAME.match(key):
            raise ValueError('invalid unknown field name')
        value = _json_value(unknown[key])
        budget += len(key) + len(json.dumps(value, sort_keys=True, allow_nan=False))
        row[key] = value
    if budget > UNKNOWN_BUDGET:
        raise ValueError('unknown fields exceed the per-record budget')
    return row


def unknown_fields(row):
    """Fields of a stored row this version does not understand. Statistics never read them."""
    return dict((key, row[key]) for key in row if key not in FIELDS)
