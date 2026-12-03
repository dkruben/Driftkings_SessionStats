"""Phase 10B: financial engine, matched aggregation, contract, collector mapping and optional-field preservation.

All values are synthetic except the arithmetic regression, which repeats the previously recorded screenshot values
as arithmetic only. It is not proof of the native field mapping."""
import os
import shutil
import tempfile
import unittest

from driftkings_sessionstats.native import battle_adapter
from driftkings_sessionstats.view import contract
from driftkings_sessionstats.statistics import finance, sessions
from driftkings_sessionstats.data import models, storage
from fixtures import NOW, TABLES, record
from test_collector import adapter, event_args, result


def fin(arena=1, gross=None, repair=0, ammunition=0, consumables=0, net=None, reserve=None,
        vehicle=1, **changes):
    values = dict(gross_credits=gross, repair_cost=repair, ammunition_cost=ammunition,
                  consumables_cost=consumables, net_credits=net, reserve_credits=reserve,
                  vehicle_id=vehicle)
    values.update(changes)
    return record(arena, **values)


class EngineTests(unittest.TestCase):
    def test_profitable_battle_is_derived_and_complete(self):
        view = finance.battle_finance(fin(gross=5000, repair=1000, ammunition=2000, consumables=500))
        self.assertEqual(view['calculated_net'], 1500)
        self.assertEqual(view['effective_net'], 1500)
        self.assertEqual(view['net_source'], 'derived')
        self.assertEqual(view['reconciliation'], 'derived_only')
        self.assertTrue(view['complete'])

    def test_loss_making_battle_keeps_the_sign(self):
        view = finance.battle_finance(fin(gross=1000, repair=800, ammunition=2000))
        self.assertEqual(view['effective_net'], -1800)
        self.assertTrue(view['effective_net'] < 0)

    def test_break_even_and_zero_expenses(self):
        self.assertEqual(finance.battle_finance(fin(gross=2500, repair=1000, ammunition=1500))['effective_net'], 0)
        zero = finance.battle_finance(fin(gross=3000))
        self.assertEqual(zero['effective_net'], 3000)
        self.assertTrue(zero['complete'])

    def test_each_missing_expense_is_unknown_never_zero(self):
        for field in ('repair_cost', 'ammunition_cost', 'consumables_cost'):
            row = fin(gross=5000, repair=1, ammunition=1, consumables=1, **{field: None})
            view = finance.battle_finance(row)
            self.assertIsNone(view['calculated_net'], field)
            self.assertIsNone(view['effective_net'], field)
            self.assertFalse(view['complete'], field)
            self.assertEqual(view['reconciliation'], 'unavailable', field)

    def test_missing_gross_leaves_net_unavailable_unless_native(self):
        view = finance.battle_finance(fin(gross=None, repair=1, ammunition=1, consumables=1))
        self.assertIsNone(view['effective_net'])
        self.assertFalse(view['complete'])
        native = finance.battle_finance(fin(gross=None, net=-7))
        self.assertEqual(native['effective_net'], -7)
        self.assertEqual(native['reconciliation'], 'native_only')

    def test_authoritative_net_takes_precedence_when_it_matches(self):
        view = finance.battle_finance(fin(gross=5000, repair=1000, ammunition=2000, consumables=500, net=1500))
        self.assertEqual(view['effective_net'], 1500)
        self.assertEqual(view['net_source'], 'native')
        self.assertEqual(view['reconciliation'], 'match')

    def test_reconciliation_mismatch_preserves_both_values(self):
        view = finance.battle_finance(fin(gross=5000, repair=1000, ammunition=2000, consumables=500, net=1400))
        self.assertEqual(view['effective_net'], 1400)
        self.assertEqual(view['calculated_net'], 1500)
        self.assertEqual(view['authoritative_net'], 1400)
        self.assertEqual(view['reconciliation'], 'mismatch')

    def test_arithmetic_regression_from_recorded_screenshot_values(self):
        # Recorded values (Phase 5): gross 19140, repair 669, ammunition 48000, consumables 0, reserve 1914.
        # Arithmetic only: this does not prove the native field mapping.
        view = finance.battle_finance(fin(gross=19140, repair=669, ammunition=48000, consumables=0, reserve=1914))
        self.assertEqual(view['calculated_net'], -29529)
        self.assertEqual(view['effective_net'], -29529)
        self.assertEqual(view['reserve'], 1914)

    def test_reserve_is_never_deducted_twice(self):
        without = finance.battle_finance(fin(gross=19140, repair=669, ammunition=48000))
        with_reserve = finance.battle_finance(fin(gross=19140, repair=669, ammunition=48000, reserve=1914))
        self.assertEqual(without['effective_net'], with_reserve['effective_net'])
        self.assertEqual(finance.battle_finance(fin(gross=100, reserve=0))['reserve'], 0)

    def test_negative_expense_is_normalized_to_magnitude(self):
        view = finance.battle_finance({'gross_credits': 5000, 'repair_cost': -669,
                                       'ammunition_cost': -48000, 'consumables_cost': 0})
        self.assertEqual(view['expenses'], {'repair': 669, 'ammunition': 48000, 'consumables': 0})
        self.assertEqual(view['calculated_net'], 5000 - 669 - 48000)

    def test_invalid_numeric_types_are_rejected(self):
        for bad in (True, False, 1.5, '1200'):
            with self.assertRaises(ValueError):
                finance.battle_finance({'gross_credits': bad, 'repair_cost': 0, 'ammunition_cost': 0,
                                        'consumables_cost': 0})
            with self.assertRaises(ValueError):
                finance.battle_finance({'gross_credits': 1, 'repair_cost': bad, 'ammunition_cost': 0,
                                        'consumables_cost': 0})
        with self.assertRaises(ValueError):
            finance.battle_finance({'reserve_credits': -1})

    def test_unknown_bonus_fields_do_not_change_the_result(self):
        plain = finance.battle_finance(fin(gross=5000, repair=1000, ammunition=2000, consumables=500))
        bonus = finance.battle_finance(dict(fin(gross=5000, repair=1000, ammunition=2000, consumables=500),
                                            premiumBonusCredits=9999, wotPlusCredits=500))
        self.assertEqual(plain['effective_net'], bonus['effective_net'])


class AggregationTests(unittest.TestCase):
    def test_matched_population_differs_from_independent_totals(self):
        rows = [fin(1, gross=4000, repair=1000, ammunition=1000, consumables=0),
                fin(2, gross=9000, repair=500, ammunition=None, consumables=0)]
        summary = finance.summarize(rows)
        self.assertEqual(summary['gross']['value'], 13000)
        self.assertEqual(summary['gross']['eligible_battles'], 2)
        self.assertEqual(summary['expenses']['ammunition']['eligible_battles'], 1)
        self.assertEqual(summary['matched']['battles'], 1)
        self.assertEqual(summary['matched']['gross'], 4000)
        self.assertEqual(summary['matched']['net'], 2000)
        self.assertEqual(summary['matched']['total_expenses'], 2000)

    def test_average_uses_battles_with_a_net_value_not_the_session_count(self):
        rows = [fin(1, gross=1000), fin(2, gross=3000), fin(3, gross=None), fin(4, gross=None, net=5)]
        summary = finance.summarize(rows)
        self.assertEqual(summary['battles'], 4)
        self.assertEqual(summary['net']['eligible_battles'], 3)
        self.assertEqual(summary['average_net'], round(float(1000 + 3000 + 5) / 3))

    def test_integer_average_rounds_half_away_from_zero(self):
        self.assertEqual(finance.summarize([fin(1, net=None, gross=1), fin(2, gross=2)])['average_net'], 2)
        self.assertEqual(finance._div_round(-3, 2), -2)
        self.assertEqual(finance._div_round(3, 2), 2)
        self.assertEqual(finance._div_round(-1, 2), -1)

    def test_profit_loss_and_break_even_counts(self):
        rows = [fin(1, gross=5000), fin(2, gross=100, repair=500), fin(3, gross=700, repair=700)]
        summary = finance.summarize(rows)
        self.assertEqual((summary['profitable_battles'], summary['loss_battles'],
                          summary['break_even_battles']), (1, 1, 1))

    def test_partial_historical_coverage_is_unavailable_not_zero(self):
        rows = [fin(1, gross=None, repair=752, ammunition=30960, consumables=0)]
        summary = finance.summarize(rows)
        self.assertIsNone(summary['gross']['value'])
        self.assertIsNone(summary['net']['value'])
        self.assertIsNone(summary['average_net'])
        self.assertEqual(summary['expenses']['repair']['value'], 752)
        self.assertEqual(summary['expenses']['consumables']['value'], 0)
        self.assertEqual(summary['matched']['battles'], 0)
        self.assertIsNone(summary['matched']['net'])

    def test_multiple_vehicles_and_unequal_counts(self):
        rows = [fin(1, vehicle=2, gross=1000), fin(2, vehicle=1, gross=500),
                fin(3, vehicle=1, gross=700), fin(4, vehicle=1, gross=None)]
        grouped = finance.by_vehicle(rows)
        self.assertEqual([key for key, _ in grouped], ['1', '2'])
        self.assertEqual(grouped[0][1]['battles'], 3)
        self.assertEqual(grouped[0][1]['net']['eligible_battles'], 2)
        self.assertEqual(grouped[1][1]['net']['value'], 1000)


class ContractFinanceTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-finance-test-')
        self.addCleanup(shutil.rmtree, self.root)
        self.history = storage.History(self.root, 'NA', 7)
        self.clock = sessions.Sessions(NOW - 1000)

    def interface(self):
        return contract.SessionData(self.history, self.clock, TABLES, {
            1: {'name': 'Test one', 'tier': 8, 'class': 'heavy'}})

    def test_finance_operation_is_bounded_paged_and_reports_coverage(self):
        self.history.upsert_many([fin(1, gross=5000, repair=1000, ammunition=0, consumables=0, reserve=500),
                                  fin(2, vehicle=2, repair=300, ammunition=200, consumables=0,
                                      battle_started_at=NOW - 500),
                                  fin(3, gross=9000, repair=1, ammunition=1, consumables=1,
                                      battle_started_at=NOW - 7 * 3600)])
        payload = storage.decode(contract.serialize(self.interface().finance('6h', NOW, limit=1)))
        self.assertEqual(payload['summary']['battles'], 2)
        self.assertEqual(payload['summary']['matched']['battles'], 1)
        self.assertEqual(payload['page']['total'], 2)
        self.assertEqual(payload['page']['next_offset'], 1)
        # Newest first: arena 1 (NOW-300) precedes arena 2 (NOW-500).
        first = payload['page']['items'][0]
        self.assertEqual(first['arena_id'], '1')
        self.assertEqual(first['gross'], 5000)
        self.assertEqual(first['reconciliation'], 'derived_only')
        second = storage.decode(contract.serialize(self.interface().finance('6h', NOW, offset=1, limit=1)))
        item = second['page']['items'][0]
        self.assertEqual(item['arena_id'], '2')
        self.assertIsNone(item['gross'])
        self.assertIsNone(item['effective_net'])
        self.assertEqual(item['reconciliation'], 'unavailable')
        self.assertLessEqual(len(payload['vehicles']['items']), finance.MAX_VEHICLES)

    def test_finance_vehicle_filter_and_empty_period(self):
        self.history.upsert_many([fin(1, gross=5000, vehicle=1), fin(2, gross=7000, vehicle=2)])
        only = self.interface().finance('24h', NOW, vehicle_id='2')
        self.assertEqual(only['summary']['battles'], 1)
        empty = self.interface().finance('24h', NOW, vehicle_id='9')
        self.assertEqual(empty['summary']['battles'], 0)
        self.assertIsNone(empty['summary']['net']['value'])

    def test_reset_excludes_earlier_battles_and_boundary_is_inclusive(self):
        self.history.upsert_many([fin(1, gross=5000, battle_started_at=NOW - 100),
                                  fin(2, gross=7000, battle_started_at=NOW - 6 * 3600)])
        self.clock.reset(NOW - 50)
        current = self.interface().finance('current', NOW)
        self.assertEqual(current['summary']['battles'], 0)
        six = self.interface().finance('6h', NOW)
        self.assertEqual(six['summary']['battles'], 2)


class PreservationTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-finance-keep-')
        self.addCleanup(shutil.rmtree, self.root)
        self.history = storage.History(self.root, 'NA', 7)

    def test_reserve_survives_insert_enrichment_and_duplicate(self):
        self.history.upsert_many([fin(1, reserve=1914, gross=None)])
        self.history.upsert_many([fin(1, reserve=None, gross=19140)])
        row = [r for r in self.history.load() if r['arena_id'] == '1'][0]
        self.assertEqual(row['reserve_credits'], 1914)
        self.assertEqual(row['gross_credits'], 19140)

    def test_conflicting_reserve_is_refused_without_correction(self):
        self.history.upsert_many([fin(1, reserve=1914)])
        with self.assertRaises(storage.ResultConflict):
            self.history.upsert_many([fin(1, reserve=1000)])
        self.history.upsert_many([fin(1, reserve=1000)], correction=True)
        row = [r for r in self.history.load() if r['arena_id'] == '1'][0]
        self.assertEqual(row['reserve_credits'], 1000)

    def test_export_schema1_keeps_financial_fields(self):
        self.history.upsert_many([fin(1, reserve=1914, gross=19140, repair=669, ammunition=48000,
                                      consumables=0, net=-29529)])
        target = os.path.join(self.root, 'export', 'battles.json')
        self.history.export_schema1(target)
        with open(target, 'rb') as stream:
            document = storage.decode(stream.read())
        row = document['battles'][0]
        self.assertEqual((row['reserve_credits'], row['gross_credits'], row['net_credits']),
                         (1914, 19140, -29529))

    def test_legacy_schema1_file_without_financial_fields_remains_valid(self):
        legacy = record(1)
        for key in ('reserve_credits', 'gross_credits', 'net_credits'):
            legacy.pop(key, None)
        path = self.history.path
        os.makedirs(os.path.dirname(path))
        with open(path, 'wb') as stream:
            stream.write(storage.encode({'schema_version': 1, 'battles': [legacy]}))
        loaded = self.history.load()
        self.assertEqual(len(loaded), 1)
        self.assertIsNone(loaded[0]['reserve_credits'])
        self.assertIsNone(loaded[0]['gross_credits'])

    def test_schema1_and_schema2_produce_identical_finance_output(self):
        rows = [fin(1, gross=19140, repair=669, ammunition=48000, consumables=0, reserve=1914),
                fin(2, gross=5000, repair=1000, ammunition=2000, consumables=500, net=1400),
                fin(3, gross=None, repair=752, ammunition=30960, consumables=0)]
        other = tempfile.mkdtemp(prefix='dss-finance-s1-')
        self.addCleanup(shutil.rmtree, other)
        legacy = storage.History(other, 'NA', 7)
        os.makedirs(os.path.dirname(legacy.path))
        with open(legacy.path, 'wb') as stream:
            stream.write(storage.encode({'schema_version': 1, 'battles': rows}))
        self.history.upsert_many(rows)
        def summarize(history):
            window = history.window(NOW - 10 ** 6, NOW)
            return finance.summarize(window), finance.by_vehicle(window)
        self.assertEqual(summarize(legacy), summarize(self.history))

    def test_pending_result_with_reserve_survives_commit(self):
        self.history.accept(fin(1, reserve=1914, gross=19140, repair=669, ammunition=48000, consumables=0))
        for _ in range(20):
            if self.history.pending_count() == 0:
                break
            self.history.work()
        row = [r for r in self.history.load() if r['arena_id'] == '1'][0]
        self.assertEqual(row['reserve_credits'], 1914)
        self.assertEqual(row['gross_credits'], 19140)


class CollectorMappingTests(unittest.TestCase):
    def test_piggy_bank_scalar_is_collected_as_reserve(self):
        raw = result(9)
        raw['personal'][65]['piggyBank'] = 1914
        reusable, controller, _ = event_args(raw, 'win')
        row = adapter().normalize(reusable, controller, ('NA', '7'), NOW)
        self.assertEqual(row['reserve_credits'], 1914)
        self.assertIsNone(row['gross_credits'])
        self.assertIsNone(row['net_credits'])

    def test_absent_or_malformed_reserve_is_unavailable_not_zero_and_not_fatal(self):
        raw = result(10)
        reusable, controller, _ = event_args(raw, 'win')
        self.assertIsNone(adapter().normalize(reusable, controller, ('NA', '7'), NOW)['reserve_credits'])
        raw = result(11)
        raw['personal'][65]['piggyBank'] = (1914, 0)
        reusable, controller, _ = event_args(raw, 'win')
        row = adapter().normalize(reusable, controller, ('NA', '7'), NOW)
        self.assertIsNone(row['reserve_credits'])

    def test_expense_mapping_is_unchanged(self):
        reusable, controller, _ = event_args(result(12), 'win')
        row = adapter().normalize(reusable, controller, ('NA', '7'), NOW)
        self.assertEqual((row['repair_cost'], row['ammunition_cost'], row['consumables_cost']), (0, 100, 200))


class MalformedOptionalTests(unittest.TestCase):
    def test_malformed_expense_shapes_are_unavailable_and_do_not_reject_the_battle(self):
        for bad in ((100,), 'x', (1.5, 0), (True, 0)):
            raw = result(20)
            raw['personal'][65]['autoLoadCost'] = bad
            reusable, controller, _ = event_args(raw, 'win')
            row = adapter().normalize(reusable, controller, ('NA', '7'), NOW)
            self.assertIsNone(row['ammunition_cost'], bad)
            self.assertEqual(row['consumables_cost'], 200)

    def test_malformed_repair_is_unavailable_but_explicit_zero_is_kept(self):
        raw = result(21)
        raw['personal'][65]['autoRepairCost'] = -5
        reusable, controller, _ = event_args(raw, 'win')
        self.assertIsNone(adapter().normalize(reusable, controller, ('NA', '7'), NOW)['repair_cost'])
        raw = result(22)
        raw['personal'][65]['autoRepairCost'] = 0
        reusable, controller, _ = event_args(raw, 'win')
        self.assertEqual(adapter().normalize(reusable, controller, ('NA', '7'), NOW)['repair_cost'], 0)

    def test_absent_expense_is_unknown_not_zero(self):
        raw = result(23)
        del raw['personal'][65]['autoLoadCost']
        del raw['personal'][65]['autoRepairCost']
        reusable, controller, _ = event_args(raw, 'win')
        row = adapter().normalize(reusable, controller, ('NA', '7'), NOW)
        self.assertIsNone(row['ammunition_cost'])
        self.assertIsNone(row['repair_cost'])


class FinanceBridgeTests(unittest.TestCase):
    def setUp(self):
        from driftkings_sessionstats.view import dgi_ui
        from driftkings_sessionstats.core.collector import BattleCollector
        from test_ui_provider import attach_owner
        self.root = tempfile.mkdtemp(prefix='dss-finance-bridge-')
        self.addCleanup(shutil.rmtree, self.root)
        self.now = [NOW]
        self.collector = BattleCollector(self.root, None, None, None, lambda: False,
                                         lambda: self.now[0])
        self.addCleanup(self.collector.close)
        attach_owner(self.collector, self.root, 'NA', '7')
        self.history = storage.History(self.root, 'NA', 7)
        self.history.upsert_many([fin(1, gross=5000, repair=1000), fin(2, gross=9000, vehicle=2)])
        self.ui = dgi_ui.HangarUI(self.collector, lambda key: {'name': 'V' + key, 'tier': 8,
                                                              'class': 'heavyTank', 'icon': u'x'})
        self.addCleanup(self.ui.close)
        self.provider = self.ui.provider
        self.resets = {}

    def request(self, **args):
        return self.provider.request('finance', args, self.resets)

    def test_finance_is_registered_and_routed_with_the_existing_contract(self):
        from driftkings_sessionstats.view import ui_provider
        self.assertIn('finance', ui_provider.OPTIONS)
        payload = self.request(period='24h')
        self.assertEqual(payload['operation'], 'finance')
        self.assertEqual(payload['summary']['battles'], 2)
        self.assertIn('ratings', payload)
        self.assertIsNotNone(payload['revision'])
        with self.assertRaises(ValueError):
            self.provider.request('finance', {'period': '24h', 'sort': 'wn8'}, self.resets)

    def test_finance_pagination(self):
        self.history.upsert_many(fin(100 + i, gross=1000 + i,
                                     battle_started_at=NOW - 60 - i) for i in range(80))
        first = self.request(period='24h', limit=50)
        self.assertLessEqual(len(storage.encode(first)), contract.MAX_PAYLOAD)
        self.assertEqual(first['page']['total'], 82)
        self.assertEqual(len(first['page']['items']), min(50, 82))
        self.assertEqual(first['page']['next_offset'], len(first['page']['items']))
        second = self.request(period='24h', offset=first['page']['next_offset'], limit=50,
                              revision=first['revision'])
        self.assertEqual(second['page']['offset'], first['page']['next_offset'])
        self.assertIsNone(second['page']['next_offset'])

    def test_response_budget_truncates_pages_and_refuses_oversized_items(self):
        # Oversized synthetic items force the shared paging helper to respect the payload budget.
        items = [{'pad': 'x' * 2000, 'n': index} for index in range(40)]
        page = contract._page({'operation': 'finance'}, items, 0, 50)
        self.assertLessEqual(len(storage.encode(page)), contract.MAX_PAYLOAD)
        self.assertLess(len(page['page']['items']), 40)
        self.assertEqual(page['page']['next_offset'], len(page['page']['items']))
        with self.assertRaises(ValueError):
            contract._page({'operation': 'finance'}, [{'pad': 'x' * (contract.MAX_PAYLOAD + 10)}], 0, 1)

    def test_commit_invalidates_the_finance_snapshot(self):
        before = self.request(period='24h')
        self.assertEqual(before['summary']['battles'], 2)
        self.history.upsert_many([fin(3, gross=700)])
        after = self.request(period='24h')
        self.assertEqual(after['summary']['battles'], 3)
        self.assertEqual(after['summary']['gross']['value'], 5000 + 9000 + 700)

    def test_session_reset_invalidates_current_session_finance(self):
        # The session starts at NOW; the first two fixtures precede it. One battle lies inside the session.
        self.history.upsert_many([fin(3, gross=700, battle_started_at=NOW + 5, result_received_at=NOW + 10)])
        self.now[0] = NOW + 60
        self.assertEqual(self.request(period='current')['summary']['battles'], 1)
        self.collector.sessions.reset(NOW + 30)
        self.assertEqual(self.request(period='current')['summary']['battles'], 0)
        self.assertEqual(self.request(period='24h')['summary']['battles'], 3)

    def test_finance_vehicle_filter_through_bridge(self):
        payload = self.request(period='24h', vehicle_id='2')
        self.assertEqual(payload['summary']['battles'], 1)


if __name__ == '__main__':
    unittest.main()
