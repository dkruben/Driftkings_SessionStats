"""Phase 9C: Python engine against the official WNX expressions, evaluated in JavaScript by a test-only oracle.

Vectors are synthetic (tests/fixtures/wnx_reference_vectors.json). The JavaScript oracle runs only here, under
Node when it is installed. Production never runs Node. Skipped when Node is not available."""
import json
import math
import os
import shutil
import subprocess
import unittest

from driftkings_sessionstats.statistics import ratings
from fixtures import record

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)))
VECTORS = os.path.join(ROOT, 'fixtures', 'wnx_reference_vectors.json')
ORACLE = os.path.join(ROOT, 'wnx_reference_oracle.js')
NODE = shutil.which('node') if hasattr(shutil, 'which') else None


def _node_path():
    if NODE:
        return NODE
    for directory in os.environ.get('PATH', '').split(os.pathsep):
        for name in ('node', 'node.exe'):
            candidate = os.path.join(directory, name)
            if os.path.isfile(candidate):
                return candidate
    return None


def _battle(number, vehicle, damage, kills, spotted, assist):
    return record(number, vehicle_id=vehicle, damage_dealt=damage, kills=kills, spotted=spotted,
                  assistance_spotting=assist, assistance_tracking=0, assistance_stun=0)


class StructuralTests(unittest.TestCase):
    """Runs without Node: vector shape, finiteness, the single-tank step property and group eligibility."""

    def setUp(self):
        with open(VECTORS, 'rb') as stream:
            self.doc = json.loads(stream.read().decode('utf-8'))

    def test_vector_document_is_synthetic_and_complete(self):
        self.assertEqual(len(self.doc['single']), 47)
        self.assertEqual(len(self.doc['overall']), 3)
        for expected in self.doc['table'].values():
            self.assertEqual(sorted(expected), ['assist', 'damage', 'frags', 'spots'])

    def test_python_single_rows_match_the_fractional_official_expression(self):
        table = self.doc['table']
        for index, row in enumerate(self.doc['single']):
            battle = _battle(index + 1, row['vehicle'], row['damage'], row['kills'], row['spotted'],
                             row['assist'])
            value = ratings.calculate_with_policy('radio_track', [battle], table, overall=False)['value']
            self.assertIsNotNone(value)
            self.assertFalse(math.isinf(value) or math.isnan(value))
            # Single-tank values are multiples of 1.65 (official Math.round(scaled) * 1.65).
            steps = value / 1.65
            self.assertAlmostEqual(steps, round(steps), places=9, msg=row['name'])

    def test_python_overall_group_skips_missing_expected_and_weights_battles(self):
        table = self.doc['table']
        for group in self.doc['overall']:
            battles = [_battle(i + 1, b['vehicle'], b['damage'], b['kills'], b['spotted'], b['assist'])
                       for i, b in enumerate(group['battles'])]
            result = ratings.calculate_with_policy('radio_track', battles, table)
            self.assertIsNotNone(result['value'], group['name'])
            self.assertEqual(result['value'], int(result['value']))
            self.assertLessEqual(result['eligible_battles'], result['total_battles'])
        missing = self.doc['overall'][1]
        eligible = [b for b in missing['battles'] if b['vehicle'] in table]
        self.assertEqual(ratings.calculate_with_policy('radio_track', [
            _battle(i + 1, b['vehicle'], b['damage'], b['kills'], b['spotted'], b['assist'])
            for i, b in enumerate(missing['battles'])], table)['eligible_battles'], len(eligible))


class JavascriptOracleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.node = _node_path()

    def setUp(self):
        if self.node is None:
            self.skipTest('Node is not installed; the JavaScript oracle is test-only')
        with open(VECTORS, 'rb') as stream:
            self.raw = stream.read()
        self.doc = json.loads(self.raw.decode('utf-8'))
        process = subprocess.Popen([self.node, ORACLE], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE)
        output, error = process.communicate(self.raw)
        self.assertEqual(process.returncode, 0, error)
        self.js = json.loads(output.decode('utf-8'))

    def test_single_tank_values_agree_with_javascript(self):
        table = self.doc['table']
        for index, row in enumerate(self.doc['single']):
            battle = _battle(index + 1, row['vehicle'], row['damage'], row['kills'], row['spotted'],
                             row['assist'])
            value = ratings.calculate_with_policy('radio_track', [battle], table, overall=False)['value']
            self.assertAlmostEqual(value, self.js['single'][index], places=9, msg=row['name'])

    def test_overall_values_agree_with_javascript_exactly(self):
        table = self.doc['table']
        for index, group in enumerate(self.doc['overall']):
            battles = [_battle(i + 1, b['vehicle'], b['damage'], b['kills'], b['spotted'], b['assist'])
                       for i, b in enumerate(group['battles'])]
            value = ratings.calculate_with_policy('radio_track', battles, table)['value']
            self.assertEqual(value, self.js['overall'][index], group['name'])

    def test_zero_and_high_performance_cases_are_covered(self):
        names = [row['name'] for row in self.doc['single']]
        for required in ('zero_all', 'zero_damage_with_assist', 'high_performance', 'fractional_single'):
            self.assertIn(required, names)
        self.assertEqual(self.js['single'][names.index('zero_all')], 0)


if __name__ == '__main__':
    unittest.main()
