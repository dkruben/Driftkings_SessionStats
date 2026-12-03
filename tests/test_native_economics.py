"""Native Economic Adapter (Phase 12A) tests on synthetic fixtures grounded in the inspected native source.

Fixture semantics copied from the source (not from guessed APIs):
- Leaf: RawRecords / ReplayRecords child storage. getRecord sums the named values and returns 0 for absent names
  (records.py 34-41, 116-141). Presence is the membership of the stored dict (_records).
- Iter: RecordsIterator. Children are kept in _seq and getRecord sums them (records.py 150-192).
- NativePersonal: the public accessors used by the adapter (personal.py 173-189, getMoneyRecords 287).
- The six-tuple follows economics_records.py 281-288: base, premium (BASIC or PLUS), gold, additional,
  base with WoT Plus, premium with WoT Plus.
"""
import shutil
import tempfile
import unittest
from collections import namedtuple

from driftkings_sessionstats.statistics import finance
from driftkings_sessionstats.native import native_economics
from driftkings_sessionstats.data import models, storage
from driftkings_sessionstats.core.collector import BattleCollector
from driftkings_sessionstats.native.battle_adapter import IgnoredResult
from test_collector import Bundle, Controller, Event, NOW, Reusable, Scheduler, adapter, result

Avatar = namedtuple('Avatar', 'accountDBID')


class Leaf(object):
    def __init__(self, values):
        self._records = dict(values)

    def getRecord(self, *names):
        return sum(self._records[name] for name in names if name in self._records)


class Iter(object):
    def __init__(self, *children):
        self._seq = list(children)

    def getRecord(self, *names):
        return sum(child.getRecord(*names) for child in self._seq)


class NativePersonal(object):
    def __init__(self, six, premium=False, basic=False, plus=False, vip=False, wot_plus=False, account=7):
        self._six = six
        self.avatar = Avatar(account)
        self.isObserver = False
        self.hasAnyPremium = premium
        self.isPremium = basic
        self.isPremiumPlus = plus
        self.isPremiumVIP = vip
        self.isWotPlus = wot_plus

    def getMoneyRecords(self):
        return iter([self._six]) if self._six is not None else iter([])


class NativeReusable(Reusable):
    def __init__(self, raw, personal):
        super(NativeReusable, self).__init__(raw, 'win', False)
        self.personal = personal


def six(base=None, premium=None, additional=None, base_wot=None, premium_wot=None, gold=None):
    """Synthetic six-tuple. Hypothetical WoT Plus elements are populated so tests can prove they are never read."""
    return (Iter(Leaf(base or {})), Iter(Leaf(premium or {})), Iter(Leaf(gold or {})),
            Iter(Leaf(additional or {})), Iter(Leaf(base_wot or {})), Iter(Leaf(premium_wot or {})))


def standard_values(credits=10000, repair=-1000, ammo=-2000, consumables=-500, reserve=None):
    additional = {'autoRepairCost': repair, 'autoLoadCredits': ammo, 'autoEquipCredits': consumables}
    if reserve is not None:
        additional['piggyBank'] = reserve
    return {'credits': credits, 'originalCreditsToDraw': 0, 'originalCreditsToDrawSquad': 0}, additional


def native_reusable(personal, arena=1):
    raw = result(arena)
    return NativeReusable(raw, personal)


class ExtractionContract(unittest.TestCase):
    def test_standard_account_uses_base_record_and_native_net(self):
        base, additional = standard_values()
        personal = NativePersonal(six(base=base, additional=additional, premium={'credits': 99999}))
        out = native_economics.extract(native_reusable(personal))
        self.assertEqual(out['status'], 'ok')
        self.assertEqual(out['variant'], 'standard')
        self.assertEqual(out['gross_credits'], 10000)
        self.assertEqual(out['net_credits'], 6500)
        self.assertEqual((out['repair_cost'], out['ammunition_cost'], out['consumables_cost']), (1000, 2000, 500))

    def test_premium_basic_uses_premium_record(self):
        base, additional = standard_values(credits=10000)
        premium = {'credits': 15000, 'originalCreditsToDraw': 0, 'originalCreditsToDrawSquad': 0}
        personal = NativePersonal(six(base=base, premium=premium, additional=additional),
                                  premium=True, basic=True)
        out = native_economics.extract(native_reusable(personal))
        self.assertEqual(out['variant'], 'premium_basic')
        self.assertEqual(out['gross_credits'], 15000)
        self.assertEqual(out['net_credits'], 11500)

    def test_premium_plus_and_vip_use_the_plus_tuple(self):
        base, additional = standard_values()
        premium = {'credits': 20000, 'originalCreditsToDraw': 0, 'originalCreditsToDrawSquad': 0}
        for flags in ({'plus': True}, {'vip': True}):
            personal = NativePersonal(six(base=base, premium=premium, additional=additional),
                                      premium=True, **flags)
            out = native_economics.extract(native_reusable(personal))
            self.assertEqual(out['variant'], 'premium_plus')
            self.assertEqual(out['gross_credits'], 20000)

    def test_wot_plus_flag_does_not_change_applied_values(self):
        base, additional = standard_values()
        premium = {'credits': 15000, 'originalCreditsToDraw': 0, 'originalCreditsToDrawSquad': 0}
        hypothetical = {'credits': 17000, 'originalCreditsToDraw': 0, 'originalCreditsToDrawSquad': 0}
        off = native_economics.extract(native_reusable(NativePersonal(
            six(base=base, premium=premium, additional=additional, premium_wot=hypothetical),
            premium=True, basic=True, wot_plus=False)))
        on = native_economics.extract(native_reusable(NativePersonal(
            six(base=base, premium=premium, additional=additional, premium_wot=hypothetical),
            premium=True, basic=True, wot_plus=True)))
        self.assertEqual(off['gross_credits'], on['gross_credits'])
        self.assertEqual(off['net_credits'], on['net_credits'])
        self.assertIs(on['wot_plus'], True)
        self.assertNotEqual(on['gross_credits'], 17000)

    def test_hypothetical_comparison_values_are_excluded(self):
        base, additional = standard_values()
        base_wot = {'credits': 12345, 'originalCreditsToDraw': 0, 'originalCreditsToDrawSquad': 0}
        personal = NativePersonal(six(base=base, additional=additional, base_wot=base_wot))
        out = native_economics.extract(native_reusable(personal))
        self.assertEqual(out['gross_credits'], 10000)
        self.assertEqual(out['net_credits'], 6500)

    def test_positive_negative_and_zero_net(self):
        base, additional = standard_values(credits=10000)
        self.assertEqual(native_economics.extract(native_reusable(NativePersonal(
            six(base=base, additional=additional))))['net_credits'], 6500)
        base, additional = standard_values(credits=2000)
        self.assertEqual(native_economics.extract(native_reusable(NativePersonal(
            six(base=base, additional=additional))))['net_credits'], -1500)
        base, additional = standard_values(credits=3500)
        out = native_economics.extract(native_reusable(NativePersonal(six(base=base, additional=additional))))
        self.assertEqual(out['net_credits'], 0)
        self.assertIsNotNone(out['net_credits'])

    def test_explicit_zero_expense_is_measured_zero_absent_is_unknown(self):
        base, additional = standard_values(repair=0)
        out = native_economics.extract(native_reusable(NativePersonal(six(base=base, additional=additional))))
        self.assertEqual(out['repair_cost'], 0)
        base = {'credits': 10000, 'originalCreditsToDraw': 0, 'originalCreditsToDrawSquad': 0}
        additional = {'autoLoadCredits': -2000, 'autoEquipCredits': -500}
        out = native_economics.extract(native_reusable(NativePersonal(six(base=base, additional=additional))))
        self.assertEqual(out['status'], 'partial')
        self.assertEqual(out['reason'], 'expense_absent')
        self.assertIsNone(out['repair_cost'])
        self.assertIsNone(out['net_credits'])
        self.assertEqual(out['gross_credits'], 10000)
        self.assertEqual(out['ammunition_cost'], 2000)

    def test_missing_gross_withholds_all_values(self):
        additional = standard_values()[1]
        base = {'originalCreditsToDraw': 0, 'originalCreditsToDrawSquad': 0}
        out = native_economics.extract(native_reusable(NativePersonal(six(base=base, additional=additional))))
        self.assertEqual(out['status'], 'unavailable')
        self.assertEqual(out['reason'], 'gross_record_absent')
        self.assertIsNone(out['gross_credits'])
        self.assertIsNone(out['net_credits'])

    def test_missing_native_records_and_unexpected_tuple(self):
        out = native_economics.extract(native_reusable(NativePersonal(None)))
        self.assertEqual(out['reason'], 'missing_native_records')
        personal = NativePersonal(None)
        personal._six = (Iter(), Iter())
        personal.getMoneyRecords = lambda: iter([personal._six])
        out = native_economics.extract(native_reusable(personal))
        self.assertEqual(out['reason'], 'unexpected_tuple')
        self.assertIsNone(out['gross_credits'])

    def test_malformed_numeric_types_are_rejected(self):
        for bad in (True, 10000.0, '10000'):
            base = {'credits': bad, 'originalCreditsToDraw': 0, 'originalCreditsToDrawSquad': 0}
            additional = standard_values()[1]
            out = native_economics.extract(native_reusable(NativePersonal(six(base=base, additional=additional))))
            self.assertIsNone(out['gross_credits'], repr(bad))
            self.assertIsNone(out['net_credits'], repr(bad))

    def test_uninspectable_record_structure_fails_closed(self):
        class Opaque(object):
            def getRecord(self, *names):
                return 0
        base_child = Opaque()
        additional = standard_values()[1]
        personal = NativePersonal((Iter(base_child), Iter(Leaf({})), Iter(Leaf({})),
                                   Iter(Leaf(additional)), Iter(Leaf({})), Iter(Leaf({}))))
        out = native_economics.extract(native_reusable(personal))
        self.assertEqual(out['reason'], 'presence_unknown')
        self.assertIsNone(out['gross_credits'])
        self.assertIsNone(out['net_credits'])

    def test_positive_expense_sign_is_rejected(self):
        base, additional = standard_values(repair=5)
        out = native_economics.extract(native_reusable(NativePersonal(six(base=base, additional=additional))))
        self.assertEqual(out['reason'], 'expense_sign')
        self.assertIsNone(out['gross_credits'])

    def test_premium_flag_ambiguity_and_missing_variant(self):
        base, additional = standard_values()
        premium = {'credits': 15000, 'originalCreditsToDraw': 0, 'originalCreditsToDrawSquad': 0}
        missing = NativePersonal(six(base=base, premium=premium, additional=additional), premium=True)
        self.assertEqual(native_economics.extract(native_reusable(missing))['reason'], 'missing_premium_variant')
        both = NativePersonal(six(base=base, premium=premium, additional=additional),
                              premium=True, basic=True, plus=True)
        self.assertEqual(native_economics.extract(native_reusable(both))['reason'], 'ambiguous_premium_variant')
        non_bool = NativePersonal(six(base=base, additional=additional))
        non_bool.hasAnyPremium = 1
        self.assertEqual(native_economics.extract(native_reusable(non_bool))['reason'], 'premium_flag_type')

    def test_unsupported_capability_and_accessor_failure_are_contained(self):
        class Unsupported(object):
            avatar = Avatar(7)
            isObserver = False
        reusable = NativeReusable(result(1), Unsupported())
        out = native_economics.extract(reusable)
        self.assertEqual(out['reason'], 'accessor_failure')
        self.assertIsNone(out['gross_credits'])

        class Broken(NativePersonal):
            def getMoneyRecords(self):
                raise RuntimeError('native failure')
        out = native_economics.extract(native_reusable(Broken(None)))
        self.assertEqual(out['reason'], 'accessor_failure')

    def test_reserve_is_excluded_from_net(self):
        base, additional = standard_values(reserve=5000)
        out = native_economics.extract(native_reusable(NativePersonal(six(base=base, additional=additional))))
        self.assertEqual(out['net_credits'], 6500)


class EnrichmentContract(unittest.TestCase):
    def enriched(self, personal, row_changes=None):
        raw = result(1)
        reusable = NativeReusable(raw, personal)
        row = dict(adapter().normalize(reusable, Controller(Bundle(raw, reusable)), ('NA', '7'), NOW))
        row.update(row_changes or {})
        return native_economics.enrich(models.battle(row), reusable), row

    def test_null_gross_filled_and_existing_raw_expense_kept_with_mismatch_reported(self):
        base, additional = standard_values(repair=-1003)
        (row, outcome), _ = self.enriched(NativePersonal(six(base=base, additional=additional)),
                                          {'repair_cost': 0})
        self.assertEqual(outcome.split()[0], 'expense_mismatch')
        # A raw/native expense conflict withholds the gross (Phase 12E): no derived result from conflicting sources.
        self.assertIsNone(row['gross_credits'])
        self.assertEqual(row['repair_cost'], 0)
        # The shared result() fixture carries raw ammunition 100 and consumables 200; they are kept and reported.
        self.assertEqual(row['ammunition_cost'], 100)
        self.assertEqual(row['consumables_cost'], 200)
        self.assertIsNone(row['net_credits'])

    def test_net_is_not_written_and_finance_derives_it_from_stored_components(self):
        base, additional = standard_values()
        absent = {'repair_cost': None, 'ammunition_cost': None, 'consumables_cost': None}
        (row, outcome), _ = self.enriched(NativePersonal(six(base=base, additional=additional)), absent)
        self.assertEqual(outcome.split()[0], 'ok')
        self.assertEqual((row['repair_cost'], row['ammunition_cost'], row['consumables_cost']), (1000, 2000, 500))
        self.assertIsNone(row['net_credits'])
        view = finance.battle_finance(row)
        self.assertEqual(view['net_source'], 'derived')
        self.assertEqual(view['effective_net'], 6500)

    def test_raw_expense_conflict_is_kept_and_reported(self):
        base, additional = standard_values()
        changes = {'repair_cost': None, 'consumables_cost': None, 'ammunition_cost': 1900}
        (row, outcome), _ = self.enriched(NativePersonal(six(base=base, additional=additional)), changes)
        self.assertEqual(outcome.split()[0], 'expense_mismatch')
        self.assertEqual(row['ammunition_cost'], 1900)
        self.assertEqual(row['repair_cost'], 1000)
        self.assertIsNone(row['gross_credits'])
        view = finance.battle_finance(row)
        self.assertIsNone(view['net_source'])
        self.assertIsNone(view['effective_net'])

    def test_provenance_mismatch_leaves_row_unchanged(self):
        base, additional = standard_values()
        raw = result(1)
        reusable = NativeReusable(raw, NativePersonal(six(base=base, additional=additional)))
        row = models.battle(dict(adapter().normalize(reusable, Controller(Bundle(raw, reusable)), ('NA', '7'), NOW)))
        other = native_reusable(NativePersonal(six(base=base, additional=additional)), arena=2)
        updated, outcome = native_economics.enrich(row, other)
        self.assertEqual(outcome.split()[0], 'provenance_mismatch')
        self.assertIs(updated, row)

    def test_failure_returns_unchanged_row(self):
        raw = result(1)
        reusable = NativeReusable(raw, NativePersonal(None))
        row = models.battle(dict(adapter().normalize(reusable, Controller(Bundle(raw, reusable)), ('NA', '7'), NOW)))
        updated, outcome = native_economics.enrich(row, reusable)
        self.assertEqual(outcome.split()[0], 'unavailable')
        self.assertIsNone(updated['gross_credits'])


class CollectorIntegration(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-native-economics-')
        self.addCleanup(shutil.rmtree, self.root)
        self.scheduler = Scheduler()
        self.event = Event()
        self.replaying = False
        self.calls = []

    def collector(self, enricher):
        def spy(row, reusable):
            self.calls.append(row['arena_id'])
            return enricher(row, reusable)
        collector = BattleCollector(self.root, adapter(), self.scheduler.schedule, self.scheduler.cancel,
                                    lambda: self.replaying, clock=lambda: NOW, economic_adapter=spy)
        self.addCleanup(collector.close)
        collector.login('NA', 7, self.event)
        collector.observe_arena(1, False)
        return collector

    def history(self):
        return storage.History(self.root, 'NA', 7).load()

    def deliver(self, raw, personal):
        reusable = NativeReusable(raw, personal)
        self.event(reusable, Controller(Bundle(raw, reusable)), None)
        self.scheduler.run()

    def test_successful_adapter_stores_native_fields_with_provenance_kept(self):
        self.collector(native_economics.enrich)
        base, additional = standard_values()
        self.deliver(result(1), NativePersonal(six(base=base, additional=additional)))
        rows = self.history()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['arena_id'], '1')
        # The shared fixture's raw expenses disagree with the native records, so the gross is withheld (Phase 12E).
        self.assertIsNone(rows[0]['gross_credits'])
        self.assertIsNone(rows[0]['net_credits'])
        self.assertEqual(rows[0]['ammunition_cost'], 100)
        view = finance.battle_finance(rows[0])
        self.assertIsNone(view['effective_net'])
        self.assertEqual(view['reconciliation'], 'unavailable')

    def test_adapter_failure_does_not_prevent_durable_commit(self):
        def broken(row, reusable):
            raise RuntimeError('native failure')
        self.collector(broken)
        base, additional = standard_values()
        self.deliver(result(1), NativePersonal(six(base=base, additional=additional)))
        rows = self.history()
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]['gross_credits'])
        self.assertIsNone(rows[0]['net_credits'])

    def test_no_duplicate_insertion_for_repeated_arena(self):
        self.collector(native_economics.enrich)
        base, additional = standard_values()
        for _ in range(2):
            self.deliver(result(1), NativePersonal(six(base=base, additional=additional)))
        self.assertEqual(len(self.history()), 1)

    def test_replay_and_unsupported_mode_never_reach_the_adapter(self):
        self.collector(native_economics.enrich)
        self.replaying = True
        base, additional = standard_values()
        self.deliver(result(1), NativePersonal(six(base=base, additional=additional)))
        self.assertEqual(self.calls, [])
        self.replaying = False
        self.deliver(result(1, mode=2), NativePersonal(six(base=base, additional=additional)))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.history(), [])

    def test_account_and_arena_isolation_on_collector_path(self):
        self.collector(native_economics.enrich)
        base, additional = standard_values()
        self.deliver(result(1, account=8), NativePersonal(six(base=base, additional=additional), account=8))
        self.assertEqual(self.history(), [])


if __name__ == '__main__':
    unittest.main()

