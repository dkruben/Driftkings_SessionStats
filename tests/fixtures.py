"""Synthetic battles and published-formula input vectors."""
from driftkings_sessionstats.data import models

NOW = 1700000000
HOUR = 3600
WN8 = {
    '1': dict(damage=1000., frags=1., spots=1., defence=1., win_rate=50.),
    '2': dict(damage=2000., frags=2., spots=2., defence=2., win_rate=50.),
}
WNX = {
    '1': dict(damage=1000., frags=1., spots=1., assist=200.),
    '2': dict(damage=2200., frags=1.5, spots=2., assist=800.),
}
TABLES = {'wn8': WN8, 'wnx': WNX}


def record(arena_id=1, **changes):
    row = dict(schema_version=1, arena_id=arena_id, account_id='7', realm='NA',
               vehicle_id='1', battle_mode='random', map_id='2', map_name='Westfield',
               battle_started_at=NOW - 300, result_received_at=NOW,
               result='victory', survived=True, deaths=0, damage_dealt=1000,
               damage_received=500, assistance_spotting=100, assistance_tracking=80,
               assistance_stun=20, assistance_total=200, wnx_assistance=200,
               kills=1, spotted=1, defence_points=1, shots=10, hits=6,
               penetrations=3, base_xp=700, battle_duration=250, lifetime=240)
    row.update(changes)
    return models.battle(row)
