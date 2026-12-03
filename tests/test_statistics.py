import unittest

from driftkings_sessionstats.statistics import metrics as statistics
from fixtures import TABLES, record


class StatisticsTests(unittest.TestCase):
    def test_results_and_paired_populations(self):
        rows = [record(), record(2, damage_dealt=5000, damage_received=None,
                                 result='draw', survived=None, deaths=None,
                                 assistance_total=None, hits=None, base_xp=None),
                record(3, vehicle_id=2, damage_dealt=0, damage_received=100,
                       result='defeat', survived=False, deaths=1, kills=0,
                       hits=2, penetrations=1, shots=5, net_credits=-20)]
        summary = statistics.aggregate(rows, TABLES)
        self.assertEqual([summary[key] for key in ('victories','draws','defeats')], [1,1,1])
        for key in ('win_rate','draw_rate','defeat_rate'):
            self.assertAlmostEqual(summary[key], 100./3)
        self.assertEqual(summary['damage_dealt'], 6000)
        self.assertEqual(summary['damage_received'], 600)
        self.assertEqual(summary['average_damage_dealt'], 2000)
        self.assertEqual(summary['average_damage_received'], 300)
        self.assertAlmostEqual(summary['damage_ratio'], 1000./600)
        self.assertEqual(summary['coverage']['damage_ratio']['eligible_battles'], 2)
        self.assertEqual(summary['combined_damage'], 1400)
        self.assertEqual(summary['assistance_total'], 400)
        self.assertEqual(summary['average_assistance_total'], 200)
        self.assertEqual(summary['survival_rate'], 50)
        self.assertEqual(summary['kill_death_ratio'], 1)
        self.assertAlmostEqual(summary['hit_rate'], 800./15)
        self.assertEqual(summary['penetration_rate'], 50)
        self.assertEqual(summary['average_base_xp'], 700)
        self.assertEqual(summary['average_battle_duration'], 250)
        self.assertEqual(summary['average_lifetime'], 240)
        self.assertEqual(summary['net_credits'], -20)
        self.assertNotIn('gross_credits', summary)
        grouped = statistics.by_vehicle(rows, TABLES)
        self.assertEqual(grouped['1']['battles'], 2)
        self.assertEqual(sum(item['battles'] for item in grouped.values()), summary['battles'])

    def test_zero_denominators_and_empty(self):
        item = statistics.aggregate([record(shots=0,hits=0,damage_received=0)])
        for key in ('damage_ratio','hit_rate','penetration_rate','kill_death_ratio'):
            self.assertIsNone(item[key])
        self.assertEqual(item['damage_received'], 0)
        self.assertEqual(item['coverage']['damage_ratio']['eligible_battles'], 1)
        empty = statistics.aggregate([])
        self.assertEqual(empty['battles'], 0)
        self.assertIsNone(empty['win_rate'])
        self.assertIsNone(empty['wn8']['value'])
        self.assertIsNone(empty['coverage']['damage_dealt']['coverage'])
