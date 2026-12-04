"""Read-side snapshot and validated UI operations for the active account."""
import collections
import errno
import os
import re

from ..color_scale import scale as color_scale
from ..data import models, storage
from ..statistics import ratings
from . import contract

PERIODS = ('current', '6h', '24h', '7d')
OPTIONS = {
    'card': (), 'overview': (), 'vehicle': ('vehicle_id',),
    'vehicles': ('offset', 'limit', 'sort', 'descending', 'search', 'tier', 'vehicle_class'),
    'history_page': ('offset', 'limit', 'vehicle_id'),
    'finance': ('offset', 'limit', 'vehicle_id'),
    'refresh': (), 'reset': ('confirmed', 'request_id'),
}
TOKEN = re.compile(r'\A[A-Za-z0-9_-]{1,64}\Z')
MAX_RESETS = 128
# Bounded snapshot cache. Entries are reused only for the same storage revision, the same snapshot time, the same
# reset and rating state, and within CACHE_TTL seconds. Rolling windows are never reused beyond that.
CACHE_SIZE = 32
CACHE_TTL = 30.0


def _stamp(path):
    try:
        info = os.stat(path)
    except OSError as error:
        if error.errno == errno.ENOENT:
            return None
        raise
    return info.st_size, getattr(info, 'st_mtime_ns', info.st_mtime), info.st_ctime, info.st_ino


def _dataset_identity(table):
    """WN8 table identity: its checksum, table date and revision label. None when absent."""
    if not table:
        return None
    meta = table['metadata']
    return meta.get('sha256'), meta.get('table_date'), meta.get('version')


def _wnx_state(cache):
    """The WNX dataset state: (status, expected-value table or None, semantic identity).

    Identity (W1): the checksum of the normalized calculation table, with the formula and the assistance
    definition of the dataset and the selected production policy. Raw bytes, source, import date, revision label
    and fallback provenance are excluded, so a metadata-only change keeps numeric results valid. A changed, added
    or removed expected value, a different formula or a different policy changes the identity. The checksum is
    verified when the file is loaded, which happens only when its stamp changes.

    Status: 'available' (usable), 'missing' (no dataset), 'invalid' (corrupt: nothing is reused from an earlier
    dataset), 'incompatible' (the dataset's assistance definition or formula does not match this engine and the
    selected policy) or 'disabled' (no policy selected). Anything but 'available' leaves WNX unavailable."""
    policy = ratings.SELECTED_WNX_POLICY
    try:
        document = cache.load('wnx')
    except storage.CorruptData:
        return 'invalid', None, 'invalid'
    if document is None:
        return 'missing', None, None
    meta = document['metadata']
    identity = (meta.get('table_sha256'), meta.get('formula_version'), meta.get('assistance_definition'), policy)
    if policy is None:
        return 'disabled', None, identity
    try:
        return 'available', ratings.wnx_table_for_policy(document, policy), identity
    except ValueError:
        return 'incompatible', None, identity


class _Snapshot(object):
    def __init__(self, records):
        self.records = records

    def load(self):
        return self.records


class UIDataProvider(object):
    def __init__(self, collector, vehicle_lookup=None):
        self.collector = collector
        self.vehicle_lookup = vehicle_lookup
        self.cache = ratings.ExpectedCache(collector.root)
        self.colors = color_scale.load(collector.root)
        self._classes_logged = False
        self.owner = None
        self.context = 0
        self.revision = 0
        self._data = None
        self._as_of = None
        self._cache_stamp = None
        self._rating_status = None
        self._identity = None
        self._wn8 = None
        self._history = None
        self._cache = collections.OrderedDict()

    def invalidate(self):
        self.revision += 1
        self._data = None
        self._as_of = None
        self._cache.clear()

    def sync_context(self):
        if self.owner != self.collector.owner:
            self.owner = self.collector.owner
            self._history = None
            self.context += 1
            self.invalidate()

    def _history_for_owner(self):
        if self._history is None:
            self._history = storage.History(self.collector.root, *self.owner)
        return self._history

    def _snapshot(self):
        self.sync_context()
        if self.owner is None:
            raise ValueError('account_unavailable')
        path = self.cache._path('wn8')
        wnx_path = self.cache._path('wnx')
        stamp = (_stamp(path), _stamp(path + '.previous'), _stamp(wnx_path), _stamp(wnx_path + '.previous'))
        if self._rating_status is None or stamp != self._cache_stamp:
            try:
                table = self.cache.load('wn8')
                status = 'available' if table is not None else 'missing'
            except storage.CorruptData:
                table, status = None, 'invalid'
            self._cache_stamp = stamp
            wnx_status, wnx_table, wnx_identity = _wnx_state(self.cache)
            tables = {}
            if table:
                tables['wn8'] = table['data']
            if wnx_table:
                tables['wnx'] = wnx_table
            self._wn8 = tables or None
            self._rating_status = {'wn8': status, 'wnx': wnx_status}
            # Identity of every rating input that can change a result.
            self._identity = (_dataset_identity(table), wnx_identity)
            self.invalidate()
        if self._data is None:
            self._data = contract.SessionData(self._history_for_owner(), self.collector.sessions,
                                              self._wn8, lookup=self.vehicle_lookup)
            self._as_of = self.collector.clock()
        return self._data

    def _cache_key(self, operation, period, args):
        """Every input that can change a period result. None when the storage state is not a valid revision."""
        storage_revision = self._history_for_owner().revision_key()
        if storage_revision is None:
            return None
        canonical = tuple(sorted((name, repr(value)) for name, value in args.items()))
        return (self.owner, operation, period, canonical, self.revision, self._as_of,
                self.collector.sessions.started_at, repr(self._rating_status), repr(self._identity),
                storage_revision)

    def _cache_get(self, key):
        entry = self._cache.get(key)
        if entry is None:
            return None
        stored_at, raw = entry
        if self.collector.clock() - stored_at > CACHE_TTL:
            del self._cache[key]
            return None
        return storage.decode(raw)

    def _cache_put(self, key, result):
        self._cache.pop(key, None)                 # Python 2.7 has no move_to_end: re-insert as the newest entry
        self._cache[key] = (self.collector.clock(), storage.encode(result))
        while len(self._cache) > CACHE_SIZE:
            self._cache.popitem(last=False)

    def _result(self, payload):
        payload.update(revision=str(self.revision), as_of=self._as_of,
                       ratings=self._rating_status, periods=PERIODS)
        color_scale.annotate(payload, self.colors)
        if self.colors is not None:
            payload['colors'] = color_scale.palette(self.colors)
            if not self._classes_logged and isinstance(payload.get('summary'), dict):
                # Bounded: one line for the first classified response; labels only, no values or payload.
                self._classes_logged = True
                labels = payload['summary'].get('classes', {})
                color_scale.LOG.info('colour classes attached to first response wn8=%s win_rate=%s',
                                     labels.get('wn8', {}).get('label'), labels.get('win_rate', {}).get('label'))
        contract.serialize(payload)
        return payload

    def request(self, operation, args, resets):
        if operation not in OPTIONS or not isinstance(args, dict):
            raise ValueError('invalid_request')
        if set(args) - set(OPTIONS[operation]) - {'period', 'revision'}:
            raise ValueError('invalid_arguments')
        if args.get('vehicle_id') is not None and not isinstance(args['vehicle_id'], models.TEXT):
            raise ValueError('invalid_vehicle_id')
        period = args.get('period', 'current')
        if period not in PERIODS:
            raise ValueError('invalid_period')
        self.sync_context()
        if self.owner is None:
            raise ValueError('account_unavailable')
        if operation == 'refresh':
            self._rating_status = None
        data = self._snapshot()
        revision = args.get('revision')
        if operation == 'reset':
            return self._reset(data, period, revision, args, resets)
        if operation != 'refresh' and (revision is not None or args.get('offset', 0) != 0):
            if revision != str(self.revision):
                raise ValueError('stale_revision')
        method, options = {
            'card': data.card, 'overview': data.overview, 'refresh': data.overview,
            'vehicles': data.vehicles, 'vehicle': data.vehicle, 'history_page': data.history_page,
            'finance': data.finance,
        }[operation], dict((key, args[key]) for key in OPTIONS[operation] if key in args)
        if operation == 'vehicle' and 'vehicle_id' not in options:
            raise ValueError('vehicle_id_required')
        key = self._cache_key(operation, period, args)
        if key is not None:
            hit = self._cache_get(key)
            if hit is not None:
                return hit
        # Paging can use slightly less than the core budget after transport metadata is added.
        while True:
            payload = method(period, now=self._as_of, **options)
            try:
                result = self._result(payload)
                break
            except ValueError:
                count = len(payload.get('page', {}).get('items', ()))
                if count <= 1:
                    raise
                options['limit'] = count - 1
        if key is not None and self._data.last_revision == key[-1]:
            self._cache_put(key, result)           # read under the same revision as the key: safe to reuse
        return result

    def _reset(self, data, period, revision, args, resets):
        key = args.get('request_id')
        if period != 'current' or args.get('confirmed') is not True:
            raise ValueError('confirmation_required')
        if not isinstance(key, models.TEXT) or not TOKEN.match(key):
            raise ValueError('invalid_request_id')
        if key in resets:
            return resets[key]
        if revision != str(self.revision):
            raise ValueError('stale_revision')
        if len(resets) >= MAX_RESETS:
            raise ValueError('reset_limit')
        payload = data.reset(confirmed=True, now=self.collector.clock())
        self.revision += 1
        self._as_of = payload['session']['generated_at']
        # Reuse unchanged history and rating data after the logical reset.
        resets[key] = self._result(payload)
        return resets[key]
