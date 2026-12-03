import unittest

from driftkings_sessionstats.data import models, storage
from fixtures import NOW, record


class ModelTests(unittest.TestCase):
    def test_normalization_and_json(self):
        row = record(18446744073709551615, damage_received=None, kills=0,
                     net_credits=-3, map_name=u'Vehicle \U0001f680')
        self.assertEqual(row['arena_id'], '18446744073709551615')
        self.assertIsNone(row['repair_cost'])
        self.assertIsNone(row['damage_received'])
        self.assertEqual(row['kills'], 0)
        self.assertEqual(row, models.battle(storage.decode(storage.encode(row))))

    def test_invalid_fields(self):
        invalid = [('arena_id', '1\n'), ('arena_id', 2 ** 64), ('account_id', '../7'),
                   ('realm', 'na'), ('vehicle_id', True), ('battle_mode', 'a X'),
                   ('result', 'won'), ('survived', 1), ('kills', -1), ('spotted', 1.2),
                   ('battle_duration', float('inf')), ('lifetime', float('nan')),
                   ('battle_ended_at', NOW+1), ('result_received_at', NOW-400),
                   ('map_name', '\nBad map'), ('map_name', u'\ud800'),
                   ('schema_version', True), ('schema_version', 2), ('unknown', 1)]
        for key, value in invalid:
            with self.assertRaises(ValueError):
                record(**{key: value})

    def test_no_inferred_assistance(self):
        row = record(assistance_total=None, wnx_assistance=None)
        self.assertIsNone(row['assistance_total'])
        self.assertIsNone(row['wnx_assistance'])
        del row['arena_id']
        with self.assertRaises(ValueError):
            models.battle(row)
