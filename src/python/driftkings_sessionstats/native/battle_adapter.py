"""Read only the personal slice of the native BattleResults controller."""
from ..data import models


class IgnoredResult(ValueError):
    """An expected result outside the collector population."""


VEHICLE_FIELDS = {
    'damage_dealt': 'damageDealt', 'damage_received': 'damageReceived',
    'assistance_spotting': 'damageAssistedRadio', 'assistance_tracking': 'damageAssistedTrack',
    'assistance_stun': 'damageAssistedStun', 'kills': 'kills', 'spotted': 'spotted',
    'defence_points': 'droppedCapturePoints', 'capture_points': 'capturePoints',
    'shots': 'shots', 'hits': 'directHits', 'penetrations': 'piercings',
    'base_xp': 'originalXP', 'lifetime': 'lifeTime', 'deaths': 'deathCount',
    'repair_cost': 'autoRepairCost',
}


def _nonnegative(value):
    """Native piggyBank is a scalar credit reserve in the personal result (additional records). Any other shape is
    kept unavailable instead of rejecting the battle: the reserve is informational and never part of net."""
    if type(value) in models.INTEGER and value >= 0:
        return value
    return None


def _credits(cost, size, field):
    """Credit element of a native cost tuple. Absent (None) stays unknown. A malformed optional cost is also kept
    unavailable rather than rejecting an otherwise valid battle. An explicit numeric zero is a measured zero."""
    if cost is None:
        return None
    if not isinstance(cost, (tuple, list)) or len(cost) != size:
        return None
    return _nonnegative(cost[0])


def _scalar_cost(value):
    """Scalar native cost (autoRepairCost). Same rule as _credits: malformed means unavailable, zero is kept."""
    return _nonnegative(value)


class BattleAdapter(object):
    def __init__(self, regular_mode, alive, outcomes, map_name=None):
        self.regular_mode = regular_mode
        self.alive = alive
        self.outcomes = outcomes
        self.map_name = map_name

    def normalize(self, reusable, controller, owner, received_at):
        if reusable.bonusType != self.regular_mode:
            raise IgnoredResult('unsupported battle mode')
        if reusable.personal.isObserver is not False:
            raise IgnoredResult('observer result')
        bundle = controller.getResults()
        if bundle.reusable is not reusable:
            raise ValueError('inconsistent result controller')
        raw = bundle.results
        common, personal = raw['common'], raw['personal']
        if models.integer(common['bonusType'], 'bonusType') != self.regular_mode:
            raise ValueError('inconsistent battle mode')
        arena = models.identifier(reusable.arenaUniqueID, 'arena_id')
        if models.identifier(raw['arenaUniqueID'], 'arena_id') != arena:
            raise ValueError('inconsistent arena')
        avatar = personal['avatar']
        account = models.identifier(avatar['accountDBID'], 'account_id')
        if account != owner[1] or account != models.identifier(
                reusable.personal.avatar.accountDBID, 'account_id'):
            raise IgnoredResult('result belongs to a different account')
        vehicles = [(key, row) for key, row in personal.items() if key != 'avatar']
        if len(vehicles) != 1:
            raise IgnoredResult('expected one personal vehicle in a regular battle')
        vehicle, data = vehicles[0]
        vehicle = models.identifier(vehicle, 'vehicle_id')
        declared_vehicle = data.get('typeCompDescr')
        if declared_vehicle is not None and models.identifier(
                declared_vehicle, 'typeCompDescr') != vehicle:
            raise ValueError('inconsistent personal vehicle')
        declared_account = data.get('accountDBID')
        if declared_account is not None and models.identifier(
                declared_account, 'account_id') != account:
            raise ValueError('inconsistent personal vehicle account')
        started = models.time_value(common['arenaCreateTime'], 'arenaCreateTime')
        if not started:
            raise ValueError('missing arenaCreateTime')
        row = dict((field, data.get(native)) for field, native in VEHICLE_FIELDS.items())
        spotting, tracking = row['assistance_spotting'], row['assistance_tracking']
        death_reason = data.get('deathReason')
        if death_reason is not None:
            models.integer(death_reason, 'deathReason', self.alive)
        map_id = common.get('arenaTypeID')
        if type(map_id) in models.INTEGER and map_id == 0:
            map_id = None  # Native common-result default for an unknown arena.
        if map_id is not None:
            map_id = models.identifier(map_id, 'arenaTypeID')
        row.update({
            'schema_version': models.SCHEMA_VERSION, 'arena_id': arena,
            'account_id': account, 'realm': owner[0], 'vehicle_id': vehicle,
            'map_id': map_id,
            'map_name': self.map_name(int(map_id)) if map_id and self.map_name else None,
            'battle_mode': 'random', 'battle_started_at': started,
            'result_received_at': received_at, 'battle_duration': common.get('duration'),
            'result': self.outcomes.get(reusable.getPersonalTeamResult()),
            'survived': death_reason == self.alive if death_reason is not None else None,
            # This is the client UI's radio + track total. Stun is shown separately.
            'assistance_total': (models.integer(spotting, 'damageAssistedRadio') +
                                 models.integer(tracking, 'damageAssistedTrack')
                                 if spotting is not None and tracking is not None else None),
            'repair_cost': _scalar_cost(data.get('autoRepairCost')),
            'ammunition_cost': _credits(data.get('autoLoadCost'), 2, 'autoLoadCost'),
            'consumables_cost': _credits(data.get('autoEquipCost'), 3, 'autoEquipCost'),
            'total_xp': avatar.get('xp'), 'free_xp': avatar.get('freeXP'),
            'reserve_credits': _nonnegative(data.get('piggyBank')),
        })
        return models.battle(row)
