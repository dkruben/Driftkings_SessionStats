"""Phase 9B: internal WNX engine, assistance policies, dataset interface and disabled-state enforcement.

All expected values here are synthetic and constructed for these tests. Nothing is derived from the Tomato.gg cache,
and no test enables WNX for production statistics."""
import math
import os
import shutil
import tempfile
import unittest

from driftkings_sessionstats.data import models, storage
from driftkings_sessionstats.statistics import ratings, metrics as statistics
from fixtures import NOW, record

EXPECTED_A = {  # vehicle 101, synthetic
    'damage': 1000., 'frags': 2., 'spots': 1.5, 'assist': 300.}
EXPECTED_B = {  # vehicle 202, synthetic
    'damage': 2500., 'frags': 3., 'spots': 2.5, 'assist': 900.}
TABLE = {'101': EXPECTED_A, '202': EXPECTED_B}
POLICY_A = 'radio_track'
POLICY_B = 'radio_track_stun'


def reference(damage, kills, spotted, assist, expected, overall):
    """Independent oracle for the published WNX shape, written separately from ratings.py."""
    ratio = (damage + 0.67 * assist) / (expected['damage'] + 0.67 * expected['assist'])
    d = max(0.0, min(ratio - 0.22, (ratio - 0.22) / 0.78))
    f = max(0.0, min(d + 0.4, (kills / expected['frags'] - 0.12) / 0.88))
    s = max(0.0, min(d + 0.2, (spotted / expected['spots'] - 0.38) / 0.62))
    raw = 750 * d + 200 * f + 50 * s
    scaled = raw * (raw / 1000.0) ** 0.45
    if overall:
        return math.floor(scaled * 1.65 + 0.5)
    return math.floor(scaled + 0.5) * 1.65


def reference_total(battles, overall=True):
    """Battle-weighted totals: sum the actuals and the per-battle expectations, then apply the formula once."""
    totals = [0.0, 0.0, 0.0, 0.0]
    expected = {'damage': 0.0, 'frags': 0.0, 'spots': 0.0, 'assist': 0.0}
    for damage, kills, spotted, assist, exp in battles:
        totals[0] += damage
        totals[1] += kills
        totals[2] += spotted
        totals[3] += assist
        for key in expected:
            expected[key] += exp[key]
    return reference(totals[0], totals[1], totals[2], totals[3], expected, overall)


def battle(number, vehicle='101', damage=1200, kills=2, spotted=2, radio=300, track=0, stun=0, **changes):
    values = dict(vehicle_id=vehicle, damage_dealt=damage, kills=kills, spotted=spotted,
                  assistance_spotting=radio, assistance_tracking=track, assistance_stun=stun)
    values.update(changes)
    return record(number, **values)


class FormulaTests(unittest.TestCase):
    def test_zero_damage_and_zero_assistance_is_a_numeric_zero(self):
        row = battle(1, damage=0, kills=0, spotted=0, radio=0, track=0, stun=0)
        result = ratings.calculate_with_policy(POLICY_A, [row], TABLE)
        self.assertEqual(result['value'], 0)
        self.assertEqual(result['eligible_battles'], 1)
        self.assertIsNotNone(result['value'])

    def test_zero_assistance_with_real_damage_is_eligible(self):
        row = battle(2, radio=0, track=0, stun=0)
        result = ratings.calculate_with_policy(POLICY_A, [row], TABLE, overall=False)
        self.assertEqual(result['eligible_battles'], 1)
        self.assertEqual(result['value'], reference(1200, 2, 2, 0, EXPECTED_A, False))

    def test_radio_only_matches_reference(self):
        row = battle(3, radio=400, track=0, stun=0)
        self.assertEqual(ratings.calculate_with_policy(POLICY_A, [row], TABLE, overall=False)['value'],
                         reference(1200, 2, 2, 400, EXPECTED_A, False))

    def test_tracking_only_matches_reference(self):
        row = battle(4, radio=0, track=350, stun=0)
        self.assertEqual(ratings.calculate_with_policy(POLICY_A, [row], TABLE, overall=False)['value'],
                         reference(1200, 2, 2, 350, EXPECTED_A, False))

    def test_stun_only_is_ignored_by_radio_track_and_used_by_radio_track_stun(self):
        row = battle(5, radio=0, track=0, stun=120)
        self.assertEqual(ratings.calculate_with_policy(POLICY_A, [row], TABLE, overall=False)['value'],
                         reference(1200, 2, 2, 0, EXPECTED_A, False))
        self.assertEqual(ratings.calculate_with_policy(POLICY_B, [row], TABLE, overall=False)['value'],
                         reference(1200, 2, 2, 120, EXPECTED_A, False))

    def test_combined_assistance_policies_differ_only_by_stun(self):
        row = battle(6, radio=200, track=150, stun=80)
        a = ratings.calculate_with_policy(POLICY_A, [row], TABLE)['value']
        b = ratings.calculate_with_policy(POLICY_B, [row], TABLE)['value']
        self.assertEqual(a, reference(1200, 2, 2, 350, EXPECTED_A, True))
        self.assertEqual(b, reference(1200, 2, 2, 430, EXPECTED_A, True))
        self.assertGreater(b, a)

    def test_missing_assistance_is_never_zero(self):
        for policy in (POLICY_A, POLICY_B):
            for field in ('assistance_spotting', 'assistance_tracking', 'assistance_stun'):
                if policy == POLICY_A and field == 'assistance_stun':
                    continue
                row = battle(7, **{field: None})
                result = ratings.calculate_with_policy(policy, [row], TABLE)
                self.assertEqual(result['eligible_battles'], 0, (policy, field))
                self.assertIsNone(result['value'])

    def test_stored_wnx_assistance_field_is_not_an_input(self):
        row = battle(8, radio=None, wnx_assistance=999)
        self.assertIsNone(ratings.wnx_assistance(row, POLICY_A))
        self.assertIsNone(ratings.calculate_with_policy(POLICY_A, [row], TABLE)['value'])

    def test_unknown_policy_is_refused(self):
        with self.assertRaises(ValueError):
            ratings.calculate_with_policy('radio_only', [battle(9)], TABLE)

    def test_high_performance_battle_is_finite_and_matches_reference(self):
        row = battle(10, damage=models.MAX_SAFE, kills=60, spotted=40, radio=0, track=0, stun=0)
        value = ratings.calculate_with_policy(POLICY_A, [row], TABLE, overall=False)['value']
        self.assertEqual(value, reference(models.MAX_SAFE, 60, 40, 0, EXPECTED_A, False))
        self.assertFalse(math.isinf(value) or math.isnan(value))

    def test_per_battle_and_overall_rounding_boundaries(self):
        for number in range(1, 61):
            damage = 300 + number * 37
            kills = number % 4
            spotted = number % 3
            assist = (number * 53) % 500
            row = battle(100 + number, damage=damage, kills=kills, spotted=spotted,
                         radio=assist, track=0, stun=0)
            per_battle = ratings.calculate_with_policy(POLICY_A, [row], TABLE, overall=False)['value']
            overall = ratings.calculate_with_policy(POLICY_A, [row], TABLE, overall=True)['value']
            self.assertEqual(per_battle, reference(damage, kills, spotted, assist, EXPECTED_A, False))
            self.assertEqual(overall, reference(damage, kills, spotted, assist, EXPECTED_A, True))
            self.assertTrue(abs(per_battle / 1.65 - round(per_battle / 1.65)) < 1e-9)

    def test_rounding_helper_at_half_steps(self):
        self.assertEqual(ratings._round_nonnegative(2.4999), 2.)
        self.assertEqual(ratings._round_nonnegative(2.5), 3.)
        self.assertEqual(ratings._round_nonnegative(2.5000001), 3.)


class AggregationTests(unittest.TestCase):
    def test_multiple_vehicle_types_use_their_own_expected_values(self):
        rows = [battle(1, vehicle='101', radio=100), battle(2, vehicle='202', damage=2600, kills=3,
                                                            spotted=3, radio=800)]
        per_vehicle = [ratings.calculate_with_policy(POLICY_A, [row], TABLE, overall=False)['value']
                       for row in rows]
        self.assertEqual(per_vehicle[0], reference(1200, 2, 2, 100, EXPECTED_A, False))
        self.assertEqual(per_vehicle[1], reference(2600, 3, 3, 800, EXPECTED_B, False))

    def test_multiple_battles_per_vehicle_are_battle_weighted(self):
        rows = [battle(1, damage=900, radio=100), battle(2, damage=1500, radio=250),
                battle(3, damage=1100, radio=50)]
        aggregate = ratings.calculate_with_policy(POLICY_A, rows, TABLE)['value']
        expected_total = reference_total([(r['damage_dealt'], r['kills'], r['spotted'],
                                           r['assistance_spotting'] + r['assistance_tracking'], EXPECTED_A)
                                          for r in rows], overall=True)
        self.assertEqual(aggregate, expected_total)

    def test_aggregate_is_not_the_mean_of_battle_ratings(self):
        rows = [battle(1, damage=900, radio=100), battle(2, damage=3000, kills=4, spotted=4, radio=600)]
        aggregate = ratings.calculate_with_policy(POLICY_A, rows, TABLE)['value']
        per_battle = [ratings.calculate_with_policy(POLICY_A, [row], TABLE)['value'] for row in rows]
        self.assertNotEqual(aggregate, sum(per_battle) / float(len(per_battle)))

    def test_missing_expected_value_is_partial_coverage_not_zero(self):
        rows = [battle(1), battle(2, vehicle='999'), battle(3, vehicle='202', damage=2000, radio=300)]
        result = ratings.calculate_with_policy(POLICY_A, rows, TABLE)
        self.assertEqual(result['eligible_battles'], 2)
        self.assertEqual(result['total_battles'], 3)
        self.assertAlmostEqual(result['coverage'], 2. / 3.)
        only_known = ratings.calculate_with_policy(POLICY_A, [rows[0], rows[2]], TABLE)['value']
        self.assertEqual(result['value'], only_known)

    def test_non_random_battles_are_excluded(self):
        rows = [battle(1), battle(2, battle_mode='onslaught')]
        result = ratings.calculate_with_policy(POLICY_A, rows, TABLE)
        self.assertEqual((result['eligible_battles'], result['total_battles']), (1, 2))


class ProductionPolicyTests(unittest.TestCase):
    """Phase 18.2: production WNX uses the owner-authorized radio_track policy (not publisher-confirmed)."""

    def test_selected_policy_is_radio_track_with_an_honest_basis(self):
        self.assertEqual(ratings.SELECTED_WNX_POLICY, POLICY_A)
        self.assertEqual(ratings.WNX_POLICY_BASIS, 'owner_authorized_evidence_supported')
        self.assertFalse(hasattr(ratings, 'CONFIRMED_WNX_POLICY'))

    def test_production_calculate_matches_the_selected_policy_and_scope(self):
        rows = [battle(1, radio=300, track=0, stun=0)]
        for overall in (True, False):
            self.assertEqual(ratings.calculate('wnx', rows, TABLE, overall),
                             ratings.calculate_with_policy(POLICY_A, rows, TABLE, overall))
        self.assertEqual(ratings.calculate('wnx', rows, TABLE, False)['value'],
                         reference(1200, 2, 2, 300, EXPECTED_A, False))
        self.assertEqual(ratings.calculate('wnx', rows, TABLE, True)['value'],
                         reference(1200, 2, 2, 300, EXPECTED_A, True))

    def test_without_a_table_wnx_is_unavailable_with_zero_coverage(self):
        rows = [battle(1, radio=300, track=0, stun=0)]
        self.assertEqual(ratings.calculate('wnx', rows, None),
                         {'value': None, 'eligible_battles': 0, 'total_battles': 1, 'coverage': 0.})

    def test_disabling_the_policy_makes_wnx_unavailable_again(self):
        saved = ratings.SELECTED_WNX_POLICY
        self.addCleanup(setattr, ratings, 'SELECTED_WNX_POLICY', saved)
        ratings.SELECTED_WNX_POLICY = None
        result = ratings.calculate('wnx', [battle(1)], TABLE)
        self.assertEqual((result['value'], result['eligible_battles']), (None, 0))

    def test_statistics_summary_carries_wnx_with_coverage(self):
        rows = [battle(1), battle(2, vehicle='202', damage=2000, radio=200), battle(3, vehicle='999')]
        summary = statistics.aggregate(rows, {'wnx': TABLE, 'wn8': None})
        self.assertEqual((summary['wnx']['eligible_battles'], summary['wnx']['total_battles']), (2, 3))
        self.assertAlmostEqual(summary['wnx']['coverage'], 2 / 3.)
        self.assertEqual(summary['wnx']['value'], reference_total(
            [(1200, 2, 2, 300, EXPECTED_A), (2000, 2, 2, 200, EXPECTED_B)]))
        self.assertIsNone(summary['wn8']['value'])

    def test_empty_history_has_no_value_and_no_coverage(self):
        self.assertEqual(ratings.calculate('wnx', [], TABLE),
                         {'value': None, 'eligible_battles': 0, 'total_battles': 0, 'coverage': None})

    def test_production_modules_never_call_the_synthetic_policy_entry_point(self):
        here = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'python',
                            'driftkings_sessionstats')
        for name in (('view', 'contract.py'), ('statistics', 'metrics.py'), ('view', 'ui_provider.py'),
                     ('core', 'collector.py'), ('data', 'storage.py'), ('statistics', 'sessions.py'),
                     ('data', 'models.py'), ('color_scale', 'scale.py')):
            with open(os.path.join(here, *name), 'rb') as stream:
                self.assertNotIn(b'calculate_with_policy', stream.read(), name)


class DatasetInterfaceTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-wnx-test-')
        self.addCleanup(shutil.rmtree, self.root)
        self.source = os.path.join(self.root, 'source.json')
        self.cache = ratings.ExpectedCache(self.root)

    def _write(self, rows, version='2026-12-01'):
        with open(self.source, 'wb') as stream:
            stream.write(storage.encode({'header': {'url': 'https://synthetic.example.test/wnx',
                                                     'version': version}, 'data': rows}))

    @staticmethod
    def _row(vehicle, **changes):
        values = {'tank_id': vehicle, 'expected_damage': 1000, 'expected_frags': 2,
                  'expected_spots': 1.5, 'expected_assistance': 300}
        values.update(changes)
        return values

    def _import(self, definition=POLICY_A, formula=ratings.WNX_FORMULA_VERSION, version='2026-12-01'):
        self._write([self._row(101), self._row(202, expected_damage=2500, expected_frags=3,
                                              expected_spots=2.5, expected_assistance=900)], version)
        return self.cache.import_file('wnx', self.source, imported_on='2026-12-01',
                                      formula_version=formula, assistance_definition=definition)

    def test_valid_import_records_identity_and_integrity(self):
        doc = self._import()
        meta = doc['metadata']
        self.assertEqual(meta['version'], '2026-12-01')
        self.assertEqual(meta['formula_version'], ratings.WNX_FORMULA_VERSION)
        self.assertEqual(meta['assistance_definition'], POLICY_A)
        self.assertEqual(meta['valid_vehicles'], 2)
        self.assertEqual(len(meta['sha256']), 64)
        self.assertEqual(len(meta['table_sha256']), 64)
        self.assertEqual(ratings.wnx_table_for_policy(doc, POLICY_A), doc['data'])

    def test_missing_identity_is_rejected(self):
        self._write([self._row(101)])
        for kwargs in ({'formula_version': None, 'assistance_definition': POLICY_A},
                       {'formula_version': ratings.WNX_FORMULA_VERSION, 'assistance_definition': None},
                       {'formula_version': ratings.WNX_FORMULA_VERSION, 'assistance_definition': 'other'}):
            with self.assertRaises(ValueError):
                self.cache.import_file('wnx', self.source, imported_on='2026-12-01', **kwargs)
        self.assertIsNone(self.cache.load('wnx'))

    def test_invalid_expected_values_are_rejected_entries(self):
        self._write([self._row(101), self._row(202, expected_damage=0),
                     self._row(303, expected_assistance=-1), self._row(404, expected_frags='2'),
                     self._row(505, expected_spots=None)])
        doc = self.cache.import_file('wnx', self.source, imported_on='2026-12-01',
                                     formula_version=ratings.WNX_FORMULA_VERSION,
                                     assistance_definition=POLICY_A)
        self.assertEqual(doc['metadata']['valid_vehicles'], 1)
        self.assertEqual(doc['metadata']['rejected_entries'], 4)

    def test_conflicting_duplicate_vehicle_rejects_the_whole_import(self):
        self._write([self._row(101), self._row(101, expected_damage=1200)])
        with self.assertRaises(ValueError):
            self.cache.import_file('wnx', self.source, imported_on='2026-12-01',
                                   formula_version=ratings.WNX_FORMULA_VERSION,
                                   assistance_definition=POLICY_A)
        self.assertIsNone(self.cache.load('wnx'))

    def test_dataset_is_refused_for_a_mismatched_policy_or_formula(self):
        doc = self._import(definition=POLICY_A)
        with self.assertRaises(ValueError):
            ratings.wnx_table_for_policy(doc, POLICY_B)
        doc['metadata']['formula_version'] = 'other-formula'
        with self.assertRaises(ValueError):
            ratings.wnx_table_for_policy(doc, POLICY_A)

    def test_dataset_revision_change_changes_the_engine_input_not_the_identity(self):
        first = self._import(version='2026-12-01')
        second = self._import(version='2026-12-02')
        self.assertNotEqual(first['metadata']['version'], second['metadata']['version'])
        self.assertEqual(first['metadata']['formula_version'], second['metadata']['formula_version'])
        rows = [battle(1, radio=300, track=0, stun=0)]
        one = ratings.calculate_with_policy(POLICY_A, rows, ratings.wnx_table_for_policy(first, POLICY_A))
        self.assertEqual(one['eligible_battles'], 1)
        changed = dict(first['data'])
        changed['101'] = dict(changed['101'], damage=2000.)
        two = ratings.calculate_with_policy(POLICY_A, rows, changed)
        self.assertNotEqual(one['value'], two['value'])


class ExistingCalculatorStillUnchangedTests(unittest.TestCase):
    def test_wn8_remains_the_same_for_the_same_battle(self):
        from fixtures import WN8
        self.assertAlmostEqual(ratings.calculate('wn8', [record()], WN8)['value'], 1681.)


if __name__ == '__main__':
    unittest.main()
