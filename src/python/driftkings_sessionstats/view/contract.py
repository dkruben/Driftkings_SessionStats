"""Bounded, transport-independent payloads for the approved prototype screens."""
from ..data import models, storage
from ..statistics import finance as finance_engine, metrics as statistics, ratings

SCHEMA_VERSION = 1
# Reserve room for a future DGI envelope.
MAX_PAYLOAD = 60 * 1024
MAX_PAGE = 50
SORTS = ('name', 'tier', 'battles', 'win_rate', 'average_damage_dealt',
         'damage_ratio', 'average_base_xp', 'wn8', 'wnx')
HISTORY_FIELDS = ('arena_id', 'vehicle_id', 'battle_started_at', 'map_id', 'map_name',
                  'result', 'damage_dealt', 'damage_received', 'assistance_total',
                  'kills', 'base_xp')
VEHICLE_FIELDS = ('name', 'nation', 'class', 'icon', 'tier')


def serialize(payload):
    data = storage.encode(payload)
    if len(data) > MAX_PAYLOAD:
        raise ValueError('payload exceeds budget')
    return data


def _page(payload, items, offset, limit, total=None):
    models.integer(offset, 'offset')
    models.integer(limit, 'limit', 1, MAX_PAGE)
    if total is None:
        total = len(items)
        items = items[offset:offset + limit]
    page = {'total': total, 'offset': offset, 'next_offset': None, 'items': []}
    payload['page'] = page
    for item in items:
        page['items'].append(item)
        page['next_offset'] = offset + len(page['items'])
        if page['next_offset'] == total:
            page['next_offset'] = None
        if len(storage.encode(payload)) > MAX_PAYLOAD:
            page['items'].pop()
            if not page['items']:
                raise ValueError('one page item exceeds payload budget')
            page['next_offset'] = offset + len(page['items'])
            break
    return payload


def _metadata(entries):
    result = {}
    for key, source in (entries or {}).items():
        key = models.identifier(key, 'vehicle_id')
        if key in result or not isinstance(source, dict):
            raise ValueError('invalid vehicle metadata')
        result[key] = {}
        for field in VEHICLE_FIELDS:
            value = source.get(field)
            if value is not None:
                value = (models.integer(value, 'tier', 1, 30) if field == 'tier' else
                         models.label(value, field, 256 if field == 'icon' else 128))
            result[key][field] = value
    return result


class SessionData(object):
    """One history and session clock, with already validated reference tables.

    Every period operation reads only the committed rows of its window. The revision key of the storage state read
    is kept in last_revision, so a caller can tell whether a cached result still describes the current storage."""
    def __init__(self, history, sessions, tables=None, vehicles=None, lookup=None):
        self.history = history
        self.sessions = sessions
        self.tables = tables or {}
        self.metadata = _metadata(vehicles)
        self.lookup = lookup
        self.last_revision = None

    def _window(self, start, now):
        if hasattr(self.history, 'window_with_revision'):
            rows, self.last_revision = self.history.window_with_revision(start, now)
            return rows
        return [row for row in self.history.load() if start <= row['battle_started_at'] <= now]

    def _select(self, operation, period, now):
        session, start, now = self.sessions.bounds(period, now)
        records = self.sessions.filter(self._window(start, now), start, now)
        return {'schema_version': SCHEMA_VERSION, 'operation': operation,
                'session': session}, records

    def reset(self, confirmed=False, now=None):
        if confirmed is not True:
            raise ValueError('reset requires confirmation')
        reset_at = self.sessions.reset(now)
        return {'schema_version': SCHEMA_VERSION, 'operation': 'reset',
                'session': {'type': 'current', 'started_at': reset_at,
                            'generated_at': reset_at}}

    def card(self, period, now=None):
        payload, records = self._select('card', period, now)
        count = len(records)
        wins = sum(row['result'] == 'victory' for row in records)
        payload['summary'] = {
            'battles': count, 'win_rate': 100. * wins / count if count else None,
            'wn8': ratings.calculate('wn8', records, self.tables.get('wn8')),
        }
        return payload

    def overview(self, period, now=None):
        payload, records = self._select('overview', period, now)
        payload['summary'] = statistics.aggregate(records, self.tables)
        return payload

    def _vehicle(self, key):
        if key not in self.metadata and self.lookup is not None:
            item = self.lookup(key)
            if item is not None:
                self.metadata.update(_metadata({key: item}))
        return dict(self.metadata.get(key, dict.fromkeys(VEHICLE_FIELDS)), vehicle_id=key)

    def vehicles(self, period, now=None, offset=0, limit=20, sort='battles',
                 descending=True, search='', tier=None, vehicle_class=None):
        if sort not in SORTS or type(descending) is not bool:
            raise ValueError('invalid vehicle ordering')
        if not isinstance(search, models.TEXT):
            raise ValueError('invalid search')
        query = models.label(search.strip(), 'search').lower() if search.strip() else ''
        if tier is not None:
            models.integer(tier, 'tier', 1, 30)
        if vehicle_class is not None:
            vehicle_class = models.label(vehicle_class, 'class').lower()
        payload, records = self._select('vehicles', period, now)
        grouped = statistics.by_vehicle(records, self.tables)
        found, missing = [], []
        for key, summary in grouped.items():
            vehicle = self._vehicle(key)
            name = vehicle.get('name')
            label = (name or key).lower()
            if query and (not name or query not in label):
                continue
            if tier is not None and tier != vehicle.get('tier'):
                continue
            if vehicle_class and vehicle_class != (vehicle.get('class') or '').lower():
                continue
            value = vehicle.get(sort) if sort in ('name', 'tier') else summary[sort]
            if sort == 'name' and value is not None:
                value = label
            if sort in ('wn8', 'wnx'):
                value = value['value']
            row = (value, label, key, {'vehicle': vehicle, 'summary': summary})
            (missing if value is None else found).append(row)
        found.sort(key=lambda row: row[1:3])
        found.sort(key=lambda row: row[0], reverse=descending)
        missing.sort(key=lambda row: row[1:3])
        return _page(payload, [row[3] for row in found + missing], offset, limit)

    def vehicle(self, period, vehicle_id, now=None):
        key = models.identifier(vehicle_id, 'vehicle_id')
        payload, records = self._select('vehicle', period, now)
        payload['vehicle'] = self._vehicle(key)
        selected = [row for row in records if row['vehicle_id'] == key]
        payload['summary'] = statistics.aggregate(selected, self.tables, overall=False)
        return payload

    def history_page(self, period, now=None, offset=0, limit=20, vehicle_id=None):
        payload, records = self._select('history', period, now)
        if vehicle_id is not None:
            vehicle_id = models.identifier(vehicle_id, 'vehicle_id')
            records = [row for row in records if row['vehicle_id'] == vehicle_id]
        payload['vehicle_id'] = vehicle_id
        records.sort(key=lambda row: (row['battle_started_at'], int(row['arena_id'])),
                     reverse=True)

        def render(row):
            item = dict((key, row[key]) for key in HISTORY_FIELDS)
            item['vehicle'] = self._vehicle(row['vehicle_id'])
            for metric in ('wn8', 'wnx'):
                item[metric] = ratings.calculate(metric, [row], self.tables.get(metric),
                                                 overall=False)
            return item
        # Only compute individual ratings for rows that could be on this page.
        models.integer(offset, 'offset')
        models.integer(limit, 'limit', 1, MAX_PAGE)
        items = [render(row) for row in records[offset:offset + limit]]
        # Page construction needs the total history count but only the selected rows.
        return _page(payload, items, offset, limit, total=len(records))

    def finance(self, period, now=None, offset=0, limit=20, vehicle_id=None):
        """Financial response contract (Phase 10B). Session summary with coverage, matched totals, a bounded list of
        vehicle summaries, and a paginated per-battle detail page. Not wired to a Gameface route yet."""
        payload, records = self._select('finance', period, now)
        if vehicle_id is not None:
            vehicle_id = models.identifier(vehicle_id, 'vehicle_id')
            records = [row for row in records if row['vehicle_id'] == vehicle_id]
        payload['vehicle_id'] = vehicle_id
        payload['summary'] = finance_engine.summarize(records)
        grouped = finance_engine.by_vehicle(records)
        payload['vehicles'] = {
            'total': len(grouped),
            'items': [{'vehicle': self._vehicle(key), 'summary': summary}
                      for key, summary in grouped[:finance_engine.MAX_VEHICLES]]}
        models.integer(offset, 'offset')
        models.integer(limit, 'limit', 1, MAX_PAGE)
        ordered = sorted(records, key=lambda row: (row['battle_started_at'], int(row['arena_id'])),
                         reverse=True)
        items = [finance_engine.battle_details(row) for row in ordered[offset:offset + limit]]
        return _page(payload, items, offset, limit, total=len(ordered))
