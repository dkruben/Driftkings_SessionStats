"""Controlled native economic diagnostic (Phase 10E). Disabled by default; never armed by the candidate itself.

Operates only after the collector has validated and normalized one personal post-battle result. It captures the
minimum economic input needed to establish the decoding contract, once, into a separate diagnostic folder. It never
writes history or cache files, never decodes, never emits GUI events, never calls native initialisation, makes no
network request, and never raises into the collector (the collector wraps every call).

Activation (local, owner only): create ``<root>\\diagnostic\\activation.json`` containing
    {"enabled": true, "realm": "EU", "account_id": "<account>"}
After one successful capture the file is renamed to ``activation.json.used`` and ``capture.json`` is written.
Disablement: delete or rename activation.json, or set DIAGNOSTIC_ENABLED = False below. Removal: delete the
``diagnostic`` folder after the analysis is recorded.
"""
import base64
import errno
import json
import os
import struct
import sys

DIAGNOSTIC_ENABLED = False          # Build-time default. Activation also requires the local activation file.
FOLDER = 'diagnostic'
ACTIVATION = 'activation.json'
CAPTURE = 'capture.json'
MAX_REPLAY_BYTES = 4096             # Packed credit replay bound (raw bytes, before base64).
MAX_OUTPUT_BYTES = 8192             # Whole capture document, as written.
MAX_ACTIVATION_BYTES = 512
MAX_SEQUENCE = 4
# Economic fields read directly from the personal vehicle result (no presenter, no decoding).
INTEGER_FIELDS = ('originalCreditsToDraw', 'originalCreditsToDrawSquad', 'achievementCredits',
                  'premiumCreditsFactor100', 'premSquadCreditsFactor100', 'wotPlusCreditsFactor100',
                  'autoRepairCost', 'piggyBank')
SEQUENCE_FIELDS = ('autoLoadCost', 'autoEquipCost')
# Battle-time variant flags from the battle-results object (not from the hangar).
FLAG_FIELDS = ('hasAnyPremium', 'isWotPlus')
MAX_SAFE = 2 ** 53 - 1
try:
    INTEGER = (int, long)            # Python 2.7 client
    TEXT = (basestring,)
    UNICODE = unicode
except NameError:  # pragma: no cover - Python 3 test runner
    INTEGER = (int,)
    TEXT = (str,)
    UNICODE = str
_NATIVE_CONFIG_MODULES = ('common.battle_results', 'battle_results')


def read_activation(root):
    """The owner's activation document, or None. Anything malformed or oversized is treated as not activated."""
    path = os.path.join(root, FOLDER, ACTIVATION)
    try:
        if os.path.getsize(path) > MAX_ACTIVATION_BYTES:
            return None
        with open(path, 'rb') as stream:
            document = json.loads(stream.read().decode('utf-8'))
    except (OSError, IOError, ValueError):
        return None
    if not isinstance(document, dict) or document.get('enabled') is not True:
        return None
    realm, account = document.get('realm'), document.get('account_id')
    if not isinstance(realm, TEXT) or not realm:
        return None
    if not isinstance(account, TEXT) or not account.isdigit():
        return None
    return {'realm': realm, 'account_id': account}


def native_state(modules):
    """Read-only view of an already initialised native battle-results configuration.

    Only attribute reads on modules that are already imported. Initialisation is never called, and no record map
    is requested. ``modules`` is a mapping of loaded modules (``sys.modules`` in the client)."""
    module = None
    for name in _NATIVE_CONFIG_MODULES:
        module = modules.get(name)
        if module is not None:
            break
    if module is None:
        return {'configuration': 'module_absent'}
    config = getattr(module, 'g_config', None)
    if not isinstance(config, dict):
        return {'configuration': 'unavailable'}
    checksums = config.get('checksums')
    if not isinstance(checksums, dict) or not checksums:
        return {'configuration': 'not_initialised'}
    return {'configuration': 'initialised', 'checksums': len(checksums)}


def _safe(value):
    """A JSON-safe copy of one native value. Anything unexpected is recorded by type, never by content."""
    if value is None or type(value) is bool:
        return value
    if type(value) in INTEGER:
        return value if abs(value) <= MAX_SAFE else 'out_of_range'
    if type(value) is float:
        return value if value == value and value not in (float('inf'), float('-inf')) else 'non_finite'
    if type(value) in (tuple, list):
        if len(value) > MAX_SEQUENCE:
            return 'too_long:%d' % len(value)
        if all(type(item) in INTEGER and abs(item) <= MAX_SAFE for item in value):
            return list(value)
        return 'malformed:%s' % type(value).__name__
    return 'type:%s' % type(value).__name__


def _credit_replay(data):
    raw = data.get('creditsReplay')
    if raw is None:
        return None
    if not isinstance(raw, (str, bytes)):
        return {'present': False, 'type': type(raw).__name__}
    size = len(raw)
    if size > MAX_REPLAY_BYTES:
        return {'present': True, 'bytes': size, 'captured': False, 'reason': 'too_large'}
    steps = struct.unpack_from('<H', raw)[0] if size >= 2 else None
    return {'present': True, 'bytes': size, 'step_count': steps, 'captured': True,
            'base64': base64.b64encode(raw).decode('ascii')}


def build_record(row, reusable, data, modules, realm, account_id):
    """The capture document. Whitelisted keys only: no other player data, identifiers or payloads."""
    flags = {}
    personal = getattr(reusable, 'personal', None)
    for name in FLAG_FIELDS:
        flags[name] = _safe(getattr(personal, name, None)) if personal is not None else None
    economy = {}
    for name in INTEGER_FIELDS:
        economy[name] = _safe(data.get(name))
    for name in SEQUENCE_FIELDS:
        economy[name] = _safe(data.get(name))
    return {
        'schema': 1, 'purpose': 'economic_contract_capture', 'realm': realm, 'account_id': account_id,
        'arena_id': row['arena_id'], 'vehicle_id': row['vehicle_id'], 'battle_mode': row['battle_mode'],
        'stored': {'repair_cost': row['repair_cost'], 'ammunition_cost': row['ammunition_cost'],
                   'consumables_cost': row['consumables_cost'], 'reserve_credits': row['reserve_credits'],
                   'gross_credits': row['gross_credits'], 'net_credits': row['net_credits']},
        'battle_time_flags': flags, 'economy': economy, 'packed_credit_replay': _credit_replay(data),
        'native_decoder': {'decoding': 'not_performed', 'record_map': 'not_accessed_by_design',
                           'configuration': native_state(modules)},
        'excluded': ['other_players', 'credentials', 'tokens', 'full_result_payload', 'server_communication'],
    }


class Probe(object):
    """Owner-activated, single-capture probe. ``observe`` returns a fixed outcome token for logs."""

    def __init__(self, root, modules=None):
        self.root = root
        self.modules = sys.modules if modules is None else modules

    def _folder(self):
        return os.path.join(self.root, FOLDER)

    def observe(self, row, reusable, controller):
        if not DIAGNOSTIC_ENABLED:
            return 'disabled'
        folder = self._folder()
        if os.path.exists(os.path.join(folder, CAPTURE)):
            return 'spent'
        activation = read_activation(self.root)
        if activation is None:
            return 'disabled'
        if row['realm'] != activation['realm'] or row['account_id'] != activation['account_id']:
            return 'scope_mismatch'
        if row['battle_mode'] != 'random':
            return 'unsupported_mode'
        results = controller.getResults().results   # read only after every cheap check has passed
        arena = results.get('arenaUniqueID')
        if type(arena) not in INTEGER + TEXT + (UNICODE,) or str(arena) != row['arena_id']:
            return 'provenance_mismatch'
        personal = results.get('personal')
        vehicles = [(key, value) for key, value in (personal or {}).items() if key != 'avatar']
        if len(vehicles) != 1 or str(vehicles[0][0]) != row['vehicle_id'] or not isinstance(vehicles[0][1], dict):
            return 'provenance_mismatch'
        record = build_record(row, reusable, vehicles[0][1], self.modules, activation['realm'],
                              activation['account_id'])
        payload = json.dumps(record, sort_keys=True, allow_nan=False, ensure_ascii=True)
        if len(payload) > MAX_OUTPUT_BYTES:
            return 'size_exceeded'
        if not os.path.isdir(folder):
            os.makedirs(folder)
        target = os.path.join(folder, CAPTURE)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0)
        descriptor = os.open(target, flags)
        try:
            with os.fdopen(descriptor, 'wb') as stream:
                stream.write(payload.encode('ascii'))
                stream.flush()
                os.fsync(stream.fileno())
        except (OSError, IOError):
            if os.path.exists(target):
                os.remove(target)
            raise
        # The activation is consumed only after the capture is durable.
        activation_path = os.path.join(folder, ACTIVATION)
        try:
            os.rename(activation_path, activation_path + '.used')
        except OSError as error:
            if error.errno != errno.ENOENT:
                raise
        return 'captured'
