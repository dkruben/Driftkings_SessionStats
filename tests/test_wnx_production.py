"""Phase 18.2: production WNX (owner-authorized radio_track policy).

Expected-value tables here are synthetic. No publisher dataset is included or required. The formula oracle is an
independent restatement of the published expressions (Tomato.gg Implementation tab; the unrounded intermediate is the
same expression unicum.gg uses); rounding is checked separately so a rounding difference is never read as a formula
defect."""
import importlib
import math
import os
import shutil
import sys
import tempfile
import unittest

from driftkings_sessionstats.core.collector import BattleCollector
from driftkings_sessionstats.data import storage
from driftkings_sessionstats.statistics import metrics as statistics
from driftkings_sessionstats.statistics import ratings, sessions
from driftkings_sessionstats.view import contract, dgi_ui
from fixtures import NOW, record
from test_ui_provider import attach_owner

TABLE = {
    '101': {'damage': 1000., 'frags': 2., 'spots': 1.5, 'assist': 300.},     # medium
    '202': {'damage': 2500., 'frags': 3., 'spots': 2.5, 'assist': 900.},     # heavy
    '303': {'damage': 400., 'frags': 0.8, 'spots': 3.0, 'assist': 450.},     # light
    '404': {'damage': 900., 'frags': 1.2, 'spots': 0.8, 'assist': 150.},     # tank destroyer
    '505': {'damage': 650., 'frags': 0.9, 'spots': 0.7, 'assist': 700.},     # SPG (stun-heavy in practice)
}
SOURCE = 'https://api.tomato.gg/api/wnx/wnx-expected-values.json'


def scaled(damage, kills, spotted, assist, expected):
    """Published expressions up to the nonlinear scaling, before the final factor and any rounding."""
    ratio = (damage + 0.67 * assist) / (expected['damage'] + 0.67 * expected['assist'])
    d = max(0.0, min(ratio - 0.22, (ratio - 0.22) / (1 - 0.22)))
    f = max(0.0, min(d + 0.4, (kills / expected['frags'] - 0.12) / (1 - 0.12)))
    s = max(0.0, min(d + 0.2, (spotted / expected['spots'] - 0.38) / (1 - 0.38)))
    raw = 750 * d + 200 * f + 50 * s
    return raw * (raw / 1000.0) ** 0.45


def unrounded(damage, kills, spotted, assist, expected):
    """The complete unrounded result (the shape unicum.gg returns)."""
    return scaled(damage, kills, spotted, assist, expected) * 1.65


def single_value(damage, kills, spotted, assist, expected):
    return math.floor(scaled(damage, kills, spotted, assist, expected) + 0.5) * 1.65


def overall_value(damage, kills, spotted, assist, expected):
    return math.floor(unrounded(damage, kills, spotted, assist, expected) + 0.5)


def combined(rows):
    totals = [0., 0., 0., 0.]
    exp = {'damage': 0., 'frags': 0., 'spots': 0., 'assist': 0.}
    for vehicle, damage, kills, spotted, assist in rows:
        for index, value in enumerate((damage, kills, spotted, assist)):
            totals[index] += value
        for key in exp:
            exp[key] += TABLE[vehicle][key]
    return totals, exp


def row(vehicle='101', damage=1200, kills=2, spotted=2, radio=300, track=0, stun=0, **changes):
    values = dict(vehicle_id=vehicle, battle_mode='random', result='victory', damage_dealt=damage, kills=kills,
                  spotted=spotted, assistance_spotting=radio, assistance_tracking=track, assistance_stun=stun)
    values.update(changes)
    return values


def wnx(rows, overall=True, table=TABLE):
    return ratings.calculate('wnx', rows, table, overall)


class AssistanceInputTests(unittest.TestCase):
    def value(self, **changes):
        return wnx([row(**changes)], overall=False)['value']

    def test_radio_and_tracking_are_summed_and_each_counts(self):
        both = self.value(radio=200, track=150)
        self.assertEqual(both, self.value(radio=350, track=0))
        self.assertEqual(both, self.value(radio=0, track=350))
        self.assertNotEqual(both, self.value(radio=0, track=0))

    def test_nonzero_stun_never_changes_wnx(self):
        base = self.value(radio=200, track=150, stun=0)
        for stun in (1, 80, 5000):
            self.assertEqual(self.value(radio=200, track=150, stun=stun), base)
        self.assertEqual(self.value(radio=0, track=0, stun=900), self.value(radio=0, track=0, stun=0))

    def test_missing_stun_does_not_affect_eligibility(self):
        for stun in (None,):
            result = wnx([row(stun=stun)])
            self.assertEqual(result['eligible_battles'], 1)
            self.assertEqual(result['value'], wnx([row(stun=0)])['value'])
        incomplete = row()
        del incomplete['assistance_stun']
        self.assertEqual(wnx([incomplete])['eligible_battles'], 1)

    def test_missing_radio_or_tracking_makes_the_battle_ineligible(self):
        for field in ('assistance_spotting', 'assistance_tracking'):
            missing = row()
            missing[field] = None
            absent = row()
            del absent[field]
            for item in (missing, absent):
                result = wnx([item, row()])
                self.assertEqual((result['eligible_battles'], result['total_battles']), (1, 2))
                self.assertEqual(result['value'], wnx([row()])['value'])
            self.assertIsNone(wnx([missing])['value'])
            self.assertEqual(wnx([missing])['coverage'], 0.)

    def test_true_zero_assistance_is_a_valid_observation(self):
        result = wnx([row(radio=0, track=0)])
        self.assertEqual(result['eligible_battles'], 1)
        self.assertEqual(result['value'], wnx([row(radio=0, track=0, stun=77)])['value'])

    def test_negative_or_invalid_values_are_rejected_not_clamped(self):
        for bad in (-1, True, '5', float('nan'), float('inf'), models_max() + 1):
            for field in ('assistance_spotting', 'assistance_tracking'):
                item = row()
                item[field] = bad
                result = wnx([item])
                self.assertEqual(result['eligible_battles'], 0, (field, bad))
                self.assertIsNone(result['value'])

    def test_wnx_assistance_helper_ignores_the_unused_stored_field(self):
        item = row(wnx_assistance=999999)
        self.assertEqual(ratings.wnx_assistance(item, 'radio_track'), 300)


def models_max():
    from driftkings_sessionstats.data import models
    return models.MAX_SAFE


class ClassCoverageTests(unittest.TestCase):
    """Synthetic light, medium, heavy, tank destroyer and SPG battles, including stun-heavy SPG results."""

    CASES = (
        ('303', 350, 1, 4, 500, 40, 0),
        ('101', 1200, 2, 2, 300, 100, 0),
        ('202', 3000, 3, 3, 400, 600, 0),
        ('404', 1100, 1, 1, 50, 120, 0),
        ('505', 600, 1, 0, 120, 450, 900),
    )

    def test_each_class_matches_the_published_expression_under_both_scopes(self):
        for vehicle, damage, kills, spotted, radio, track, stun in self.CASES:
            item = row(vehicle, damage, kills, spotted, radio, track, stun)
            raw = unrounded(damage, kills, spotted, radio + track, TABLE[vehicle])
            overall = wnx([item], True)['value']
            single = wnx([item], False)['value']
            self.assertEqual(overall, overall_value(damage, kills, spotted, radio + track, TABLE[vehicle]), vehicle)
            self.assertEqual(single, single_value(damage, kills, spotted, radio + track, TABLE[vehicle]), vehicle)
            self.assertLessEqual(abs(single - raw), 0.825 + 1e-9, 'rounding only')

    def test_spg_stun_is_excluded(self):
        spg = row('505', 600, 1, 0, 120, 450, 900)
        no_stun = dict(spg, assistance_stun=0)
        self.assertEqual(wnx([spg])['value'], wnx([no_stun])['value'])


class AggregationTests(unittest.TestCase):
    ROWS = [row('101', 1200, 2, 2, 300, 0), row('202', 2000, 3, 1, 100, 250),
            row('303', 300, 0, 3, 400, 0), row('999', 5000, 9, 9, 900, 900)]

    def test_session_value_is_one_weighted_calculation_not_an_average(self):
        result = wnx(self.ROWS, True)
        eligible = [('101', 1200, 2, 2, 300), ('202', 2000, 3, 1, 350), ('303', 300, 0, 3, 400)]
        totals, exp = combined(eligible)
        self.assertEqual(result['value'], overall_value(totals[0], totals[1], totals[2], totals[3], exp))
        self.assertEqual((result['eligible_battles'], result['total_battles']), (3, 4))
        self.assertAlmostEqual(result['coverage'], 0.75)
        singles = [wnx([item], False)['value'] for item in self.ROWS[:3]]
        self.assertNotEqual(result['value'], int(sum(singles) / 3.))

    def test_vehicles_without_expected_values_are_skipped_on_both_sides(self):
        without = wnx(self.ROWS[:3], True)['value']
        self.assertEqual(wnx(self.ROWS, True)['value'], without)

    def test_no_eligible_battle_and_empty_input(self):
        self.assertEqual(wnx([row('999')]), {'value': None, 'eligible_battles': 0, 'total_battles': 1,
                                             'coverage': 0.})
        self.assertEqual(wnx([]), {'value': None, 'eligible_battles': 0, 'total_battles': 0, 'coverage': None})

    def test_non_random_battles_are_excluded(self):
        result = wnx([row(), row(battle_mode='onslaught')])
        self.assertEqual((result['eligible_battles'], result['total_battles']), (1, 2))

    def test_by_vehicle_uses_the_single_scope_and_overview_the_overall_scope(self):
        full = [record(index, vehicle_id=item['vehicle_id'], damage_dealt=item['damage_dealt'],
                       kills=item['kills'], spotted=item['spotted'], assistance_spotting=item['assistance_spotting'],
                       assistance_tracking=item['assistance_tracking'], assistance_stun=0)
                for index, item in enumerate(self.ROWS, 1)]
        grouped = statistics.by_vehicle(full, {'wnx': TABLE})
        item = self.ROWS[0]
        self.assertEqual(grouped['101']['wnx']['value'], single_value(1200, 2, 2, 300, TABLE['101']))
        overall = statistics.aggregate(full[:1], {'wnx': TABLE})
        self.assertEqual(overall['wnx']['value'], overall_value(1200, 2, 2, 300, TABLE['101']))
        self.assertEqual(item['vehicle_id'], '101')

    def test_unrounded_intermediate_agrees_with_the_published_expression_for_many_inputs(self):
        for factor in (0., .2, .5, .8, 1., 1.3, 2., 4., 9.):
            damage = int(TABLE['101']['damage'] * factor)
            kills = int(TABLE['101']['frags'] * factor)
            spotted = int(TABLE['101']['spots'] * factor)
            assist = int(TABLE['101']['assist'] * factor)
            item = row('101', damage, kills, spotted, assist, 0)
            self.assertEqual(wnx([item], True)['value'], overall_value(damage, kills, spotted, assist, TABLE['101']),
                             factor)


class ContractIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-wnx-prod-')
        self.addCleanup(shutil.rmtree, self.root)
        self.history = storage.History(self.root, 'NA', 7)
        self.sessions = sessions.Sessions(NOW - 4000)

    def add(self, arena, vehicle, age, **changes):
        values = dict(vehicle_id=vehicle, battle_started_at=NOW - age, damage_dealt=1200, kills=2, spotted=2,
                      assistance_spotting=300, assistance_tracking=0, assistance_stun=0, assistance_total=300)
        values.update(changes)
        return record(arena, **values)

    def data(self, table=None):
        return contract.SessionData(self.history, self.sessions,
                                    {'wnx': TABLE} if table is None else table)

    def test_current_6h_24h_and_7d_periods_report_value_and_coverage(self):
        self.history.upsert_many([
            self.add(1, '101', 600),                       # current, 6h, 24h, 7d
            self.add(2, '202', 7200, damage_dealt=2000),   # 6h (before the session start), 24h, 7d
            self.add(3, '303', 30 * 3600, damage_dealt=300, kills=0, spotted=3),    # 7d only
            self.add(4, '999', 700)])                      # no expected values: counted, not eligible
        data = self.data()
        for period, battles, eligible in (('current', 2, 1), ('6h', 3, 2), ('24h', 3, 2), ('7d', 4, 3)):
            summary = data.overview(period, NOW)['summary']
            self.assertEqual(summary['battles'], battles, period)
            self.assertEqual(summary['wnx']['eligible_battles'], eligible, period)
            self.assertEqual(summary['wnx']['total_battles'], battles, period)
            self.assertIsNotNone(summary['wnx']['value'], period)

    def test_vehicle_summaries_and_individual_battles(self):
        self.history.upsert_many([self.add(1, '101', 600), self.add(2, '101', 900, damage_dealt=900)])
        data = self.data()
        vehicles = data.vehicles('7d', NOW)['page']['items']
        self.assertEqual(len(vehicles), 1)
        self.assertEqual(vehicles[0]['summary']['wnx']['value'], single_value(
            2100, 4, 4, 600, {'damage': 2000., 'frags': 4., 'spots': 3., 'assist': 600.}))
        detail = data.vehicle('7d', '101', NOW)['summary']
        self.assertEqual(detail['wnx']['eligible_battles'], 2)
        page = data.history_page('7d', NOW, limit=11)['page']['items']
        self.assertEqual(len(page), 2)
        newest = page[0]
        self.assertEqual(newest['wnx']['value'], single_value(1200, 2, 2, 300, TABLE['101']))
        self.assertEqual((newest['wnx']['eligible_battles'], newest['wnx']['total_battles']), (1, 1))

    def test_a_battle_without_assistance_inputs_keeps_wnx_unavailable_in_history(self):
        self.history.upsert_many([self.add(1, '101', 600, assistance_tracking=None)])
        item = self.data().history_page('7d', NOW)['page']['items'][0]
        self.assertIsNone(item['wnx']['value'])
        self.assertEqual(item['wnx']['coverage'], 0.)

    def test_account_isolation(self):
        other = storage.History(self.root, 'NA', 8)
        self.history.upsert_many([self.add(1, '101', 600)])
        other.upsert_many([record(2, account_id='8', vehicle_id='202', battle_started_at=NOW - 600,
                                  assistance_total=300, damage_dealt=9999)])
        summary = self.data().overview('7d', NOW)['summary']
        self.assertEqual(summary['battles'], 1)
        self.assertEqual(summary['wnx']['eligible_battles'], 1)
        mine = statistics.aggregate([self.add(1, '101', 600)], {'wnx': TABLE})['wnx']['value']
        self.assertEqual(summary['wnx']['value'], mine)

    def test_empty_session_is_unavailable_without_coverage(self):
        summary = self.data().overview('current', NOW)['summary']
        self.assertEqual(summary['battles'], 0)
        self.assertEqual(summary['wnx'], {'value': None, 'eligible_battles': 0, 'total_battles': 0,
                                          'coverage': None})

    def test_wn8_is_unchanged_by_the_presence_of_a_wnx_table(self):
        self.history.upsert_many([self.add(1, '101', 600), self.add(2, '202', 700)])
        wn8 = {'101': dict(damage=1000, frags=1, spots=1, defence=1, win_rate=50),
               '202': dict(damage=1000, frags=1, spots=1, defence=1, win_rate=50)}
        without = contract.SessionData(self.history, self.sessions, {'wn8': wn8}).overview('7d', NOW)['summary']
        both = contract.SessionData(self.history, self.sessions,
                                    {'wn8': wn8, 'wnx': TABLE}).overview('7d', NOW)['summary']
        self.assertEqual(without['wn8'], both['wn8'])
        self.assertIsNone(without['wnx']['value'])
        self.assertIsNotNone(both['wnx']['value'])
        wn8_only = ratings.calculate('wn8', [self.add(1, '101', 600)], wn8)
        self.assertEqual(wn8_only['eligible_battles'], 1)

    def test_payloads_with_wnx_stay_within_the_budget(self):
        self.history.upsert_many([self.add(i, '101', 100 + i, map_name=u'\u2603' * 128) for i in range(1, 80)])
        metadata = {'101': {'name': u'\u2603' * 128, 'icon': u'\u2603' * 256}}
        data = contract.SessionData(self.history, self.sessions, {'wnx': TABLE}, vehicles=metadata)
        for payload in (data.overview('7d', NOW), data.vehicles('7d', NOW, limit=50),
                        data.history_page('7d', NOW, limit=11), data.history_page('7d', NOW, limit=50)):
            self.assertLessEqual(len(contract.serialize(payload)), contract.MAX_PAYLOAD)


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-wnx-provider-')
        self.addCleanup(shutil.rmtree, self.root)
        self.now = [NOW]
        self.collector = BattleCollector(self.root, None, None, None, lambda: False, lambda: self.now[0])
        self.addCleanup(self.collector.close)
        attach_owner(self.collector, self.root, 'NA', '7')
        storage.History(self.root, 'NA', 7).upsert_many([
            record(1, vehicle_id='101', assistance_spotting=300, assistance_tracking=0, assistance_stun=0,
                   damage_dealt=1200, kills=2, spotted=2)])
        self.ui = dgi_ui.HangarUI(self.collector, lambda key: {'name': 'V' + key, 'tier': 8,
                                                              'class': 'mediumTank', 'icon': u'x'})
        self.addCleanup(self.ui.close)
        self.provider = self.ui.provider
        self.path = os.path.join(self.root, 'dataset.json')

    def import_dataset(self, damage=1000.0, fallback=False):
        rows = [{'tank_id': 101, 'expected_damage': damage, 'expected_frags': 2.0, 'expected_spots': 1.5,
                 'expected_assistance': 300.0, 'is_fallback': fallback}]
        with open(self.path, 'wb') as stream:
            stream.write(storage.encode({'meta': {'status': 'good', 'updated': '2026-12-01T00:00:00.000Z'},
                                         'data': rows}))
        tools = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools')
        sys.path.insert(0, tools)
        self.addCleanup(sys.path.remove, tools)
        module = importlib.import_module('import_wnx_dataset')
        return module.import_wnx(self.path, self.root, SOURCE, '2026-12-04')

    def request(self):
        return self.provider.request('overview', {'period': '7d'}, {})

    def test_importer_records_provenance_and_enables_wnx(self):
        doc = self.import_dataset(fallback=True)
        meta = doc['metadata']
        self.assertEqual(meta['source'], SOURCE)
        self.assertEqual(meta['assistance_definition'], 'radio_track')
        self.assertEqual(meta['formula_version'], ratings.WNX_FORMULA_VERSION)
        self.assertTrue(meta['version'].startswith('local-snapshot:2026-12-04:'))
        self.assertNotIn('2026-12-01T', meta['version'], 'the publisher timestamp is not a revision')
        self.assertEqual((meta['fallback_entries'], meta['valid_vehicles']), (1, 1))
        self.assertEqual(len(meta['sha256']), 64)
        self.assertEqual(len(meta['table_sha256']), 64)
        result = self.request()
        self.assertEqual(result['ratings']['wnx'], 'available')
        self.assertEqual(result['summary']['wnx']['value'], overall_value(1200, 2, 2, 300, TABLE['101']))
        self.assertEqual(result['summary']['wnx']['coverage'], 1.)
        classes = result['summary']['classes']
        self.assertIsNotNone(classes['wnx']['label'], 'WNX is classified with the existing rating scale')

    def test_a_changed_dataset_invalidates_results(self):
        self.import_dataset(damage=1000.0)
        first = self.request()['summary']['wnx']['value']
        key = self.provider._cache_key('overview', '7d', {'period': '7d'})
        self.import_dataset(damage=2000.0)
        second = self.request()['summary']['wnx']['value']
        self.assertNotEqual(first, second)
        self.assertNotEqual(key, self.provider._cache_key('overview', '7d', {'period': '7d'}))

    def test_a_policy_change_invalidates_results(self):
        self.import_dataset()
        self.request()
        before = self.provider._identity
        saved = ratings.SELECTED_WNX_POLICY
        self.addCleanup(setattr, ratings, 'SELECTED_WNX_POLICY', saved)
        ratings.SELECTED_WNX_POLICY = 'radio_track_stun'
        self.provider._rating_status = None
        result = self.request()
        self.assertNotEqual(before, self.provider._identity)
        self.assertEqual(result['ratings']['wnx'], 'incompatible')
        self.assertIsNone(result['summary']['wnx']['value'])

    def test_no_dataset_means_unavailable_and_nothing_is_created(self):
        result = self.request()
        self.assertEqual(result['ratings']['wnx'], 'missing')
        self.assertIsNone(result['summary']['wnx']['value'])
        self.assertFalse(os.path.exists(self.provider.cache._path('wnx')))


if __name__ == '__main__':
    unittest.main()
