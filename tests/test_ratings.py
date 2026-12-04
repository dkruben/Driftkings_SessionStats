import math
import os
import shutil
import tempfile
import unittest

from driftkings_sessionstats.data import models, storage
from driftkings_sessionstats.statistics import ratings
from fixtures import WN8, WNX, record


class RatingTests(unittest.TestCase):
    def test_wn8_single_and_weighted_totals(self):
        self.assertAlmostEqual(ratings.calculate('wn8', [record()], WN8)['value'], 1681.)
        rows = [record(), record(2, vehicle_id=2, result='defeat', damage_dealt=2000,
                                 kills=2, spotted=2, defence_points=2)]
        self.assertAlmostEqual(ratings.calculate('wn8', rows, WN8)['value'], 1565.)
        # Actual damage 3600 / expected 3000, all other observed ratios exactly 1.
        rows[0]['damage_dealt'] = 1600
        self.assertAlmostEqual(ratings.calculate('wn8', rows, WN8)['value'],
                               1190 * (1.2 - .22) / .78 + 375)

    def test_wnx_primary_single_calculator_vectors(self):
        # Outputs reproduced from the published Tomato.gg calculator bundle.
        cases = [(5500,3,4,100,14214.75), (0,0,0,0,0), (900,1,2,4000,6350.85),
                 (1100,1,1,0,1216.05), (1000,0,1,200,851.4),
                 (1000,1,0,200,1161.6), (1000,1,1,200,1268.85)]
        # Assistance enters as radio only (tracking and stun zero), so the vectors are unchanged.
        for damage, kills, spots, assist, expected in cases:
            row = record(damage_dealt=damage, kills=kills, spotted=spots,
                         assistance_spotting=assist, assistance_tracking=0, assistance_stun=0)
            value = ratings.calculate_with_policy('radio_track', [row], WNX, overall=False)['value']
            self.assertAlmostEqual(value, expected, places=8)
        radio_only = record(assistance_spotting=200, assistance_tracking=0, assistance_stun=0)
        self.assertEqual(ratings.calculate_with_policy('radio_track', [radio_only], WNX)['value'], 1268)
        # Phase 18.2: production WNX uses the selected radio_track policy, so it agrees with the policy entry point.
        production = ratings.calculate('wnx', [radio_only], WNX)
        self.assertEqual(production, {'value': 1268, 'eligible_battles': 1, 'total_battles': 1,
                                      'coverage': 1.})

    def test_wnx_aggregate_weighting_and_rounding(self):
        def row(number, **changes):
            changes.setdefault('assistance_tracking', 0)
            changes.setdefault('assistance_stun', 0)
            return record(number, **changes)
        rows = [row(1, damage_dealt=1200, spotted=2, assistance_spotting=700),
                row(2, damage_dealt=1200, spotted=3, assistance_spotting=800),
                row(3, vehicle_id=2, damage_dealt=3000, kills=3, spotted=2,
                    assistance_spotting=1200)]
        policy = 'radio_track'
        self.assertEqual(ratings.calculate_with_policy(policy, rows[:2], WNX)['value'], 2241)
        self.assertEqual(ratings.calculate_with_policy(policy, rows, WNX)['value'], 2371)

    def test_coverage_and_limits(self):
        complete = record(damage_dealt=models.MAX_SAFE)
        rows = [complete, record(2, vehicle_id=99), record(3, battle_mode='onslaught'),
                record(4, spotted=None)]
        value = ratings.calculate('wn8', rows, WN8)
        self.assertEqual(value['coverage'], .25)
        self.assertEqual(value['eligible_battles'], 1)
        self.assertGreater(value['value'], 1e10)
        self.assertFalse(math.isinf(value['value']) or math.isnan(value['value']))
        self.assertIsNone(ratings.calculate('wn8', rows[1:], WN8)['value'])
        self.assertIsNone(ratings.calculate('wn8', rows, None)['value'])
        wnx = ratings.calculate_with_policy('radio_track', rows, WNX)
        self.assertEqual(wnx['coverage'], .25)
        self.assertEqual(wnx['eligible_battles'], 1)
        self.assertGreater(wnx['value'], 1e10)
        self.assertFalse(math.isinf(wnx['value']) or math.isnan(wnx['value']))
        self.assertIsNone(ratings.calculate_with_policy('radio_track', rows[1:], WNX)['value'])
        unverified = record(assistance_spotting=None)
        self.assertIsNone(ratings.calculate_with_policy('radio_track', [unverified], WNX)['value'])
        self.assertEqual(ratings._round_nonnegative(4503599627370497.), 4503599627370497.)


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-cache-test-')
        self.addCleanup(shutil.rmtree, self.root)
        self.source = os.path.join(self.root, 'source.json')
        self.cache = ratings.ExpectedCache(self.root)
        self.wn8 = dict(IDNum=1, expDamage=1234, expFrag=1, expSpot=1,
                        expDef=1, expWinRate=50)

    def _write(self, data):
        with open(self.source, 'wb') as stream:
            stream.write(storage.encode({'header':{'url':'https://example.test/table',
                                                    'version':'2026-11-26'}, 'data':data}))

    def test_import_roundtrip_and_metadata(self):
        self.assertIsNone(self.cache.load('wn8'))
        self._write([self.wn8, dict(self.wn8, IDNum=2, expDef=0),
                     dict(self.wn8, IDNum=3, expWinRate=101), {'IDNum':True}])
        imported = self.cache.import_file('wn8', self.source, imported_on='2026-11-28')
        self.assertEqual(imported, self.cache.load('wn8'))
        meta = imported['metadata']
        self.assertEqual(meta['valid_vehicles'], 1)
        self.assertEqual(meta['rejected_entries'], 3)
        self.assertEqual(meta['table_date'], '2026-11-26')
        self.assertEqual(len(meta['sha256']), 64)
        self._write([{'tank_id':2, 'expected_damage':850, 'expected_frags':1,
                      'expected_spots':1, 'expected_assistance':0}])
        table = self.cache.import_file('wnx', self.source, imported_on='2026-11-28',
                                       formula_version=ratings.WNX_FORMULA_VERSION,
                                       assistance_definition='radio_track')
        self.assertEqual(table['data']['2']['assist'], 0)
        self.assertEqual(self.cache.load('wn8'), imported)

    def test_invalid_import_leaves_existing_cache(self):
        self._write([self.wn8])
        previous = self.cache.import_file('wn8', self.source)
        for rows in ([self.wn8, dict(self.wn8, IDNum='1')], [{}],
                     [dict(self.wn8, expDamage=1e-30)]):
            self._write(rows)
            with self.assertRaises(ValueError):
                self.cache.import_file('wn8', self.source)
            self.assertEqual(self.cache.load('wn8'), previous)
        with self.assertRaises(ValueError):
            self.cache.import_file('../wn8', self.source)
        path = self.cache._path('wn8')
        previous['data']['1']['damage'] += 1
        with open(path, 'wb') as stream:
            stream.write(storage.encode(previous))
        with self.assertRaises(storage.CorruptData):
            self.cache.load('wn8')
