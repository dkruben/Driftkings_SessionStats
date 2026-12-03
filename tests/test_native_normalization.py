"""Phase 12E: native economic value normalization and variant preservation (synthetic fixtures only).

The 12D synthetic fixture below states expectations copied from the latest owner report. They are fixture expectations,
not recovered runtime values. The stored battle of that arena is not reconstructed or modified here.
"""
import unittest

from driftkings_sessionstats.statistics import finance
from driftkings_sessionstats.data import models
from driftkings_sessionstats.native import native_economics as ne
from test_collector import Bundle, Controller, NOW, adapter, result
from test_native_economics import Iter, Leaf, NativePersonal, NativeReusable, native_reusable, six, standard_values


class Coefficient(object):
    """Mirrors records.CoefficientReplayRecord: getRecord returns the stored diff unchanged (records.py 87-88)."""

    def __init__(self, diff):
        self._diff = diff

    def getRecord(self):
        return self._diff


def squad_fixture(squad_diff, credits=10000, premium=False, plus=False):
    base = {'credits': credits, 'originalCreditsToDraw': 0}
    base_leaf = Leaf(base)
    base_leaf._records['originalCreditsToDrawSquad'] = Coefficient(squad_diff)
    _, additional = standard_values()
    additional_leaf = Leaf(additional)
    premium_leaf = Leaf({})
    if premium:
        premium_leaf = Leaf({'credits': credits, 'originalCreditsToDraw': 0})
        premium_leaf._records['originalCreditsToDrawSquad'] = Coefficient(squad_diff)
    tuple_ = (Iter(base_leaf), Iter(premium_leaf), Iter(Leaf({})), Iter(additional_leaf), Iter(Leaf({})),
              Iter(Leaf({})))
    return NativePersonal(tuple_, premium=premium, basic=premium and not plus, plus=plus)


class NormalizationRules(unittest.TestCase):
    def accepted(self, value, integral_float=True):
        return ne._native_value(value, 'malformed_value', integral_float)

    def rejected(self, value, integral_float=True):
        with self.assertRaises(ne.Unavailable):
            ne._native_value(value, 'malformed_value', integral_float)

    def test_integer_values_are_accepted_with_sign_and_range(self):
        self.assertEqual(self.accepted(0), 0)
        self.assertEqual(self.accepted(5000), 5000)
        self.assertEqual(self.accepted(-5000), -5000)
        self.assertEqual(self.accepted(models.MAX_SAFE), models.MAX_SAFE)
        self.rejected(models.MAX_SAFE + 1)
        self.rejected(-(models.MAX_SAFE + 1))

    def test_positive_and_negative_floating_zero_normalize_to_integer_zero(self):
        for value in (0.0, -0.0):
            normalized = self.accepted(value)
            self.assertEqual(normalized, 0)
            self.assertIs(type(normalized), int)

    def test_integral_floats_are_normalized_when_permitted(self):
        self.assertEqual(self.accepted(5.0), 5)
        self.assertEqual(self.accepted(-5.0), -5)
        self.assertIs(type(self.accepted(5.0)), int)

    def test_integral_floats_are_rejected_where_the_field_is_strict(self):
        self.rejected(0.0, integral_float=False)
        self.rejected(-0.0, integral_float=False)
        self.rejected(5.0, integral_float=False)

    def test_fractional_nan_and_infinity_are_rejected(self):
        for value in (0.5, -0.5, 2.25, float('nan'), float('inf'), float('-inf')):
            self.rejected(value)

    def test_booleans_and_strings_are_rejected(self):
        for value in (True, False, '0', '5000', u'5000', None):
            self.rejected(value)


class SquadFloatGross(unittest.TestCase):
    def test_integer_zero_squad_control(self):
        out = ne.extract(native_reusable(squad_fixture(0)))
        self.assertEqual((out['status'], out['gross_credits']), ('ok', 10000))

    def test_negative_and_positive_float_zero_squad_reconstruct_the_gross(self):
        for squad in (-0.0, 0.0):
            out = ne.extract(native_reusable(squad_fixture(squad)))
            self.assertEqual(out['status'], 'ok', repr(squad))
            self.assertEqual(out['gross_credits'], 10000)
            self.assertIs(type(out['gross_credits']), int)
            self.assertEqual(out['net_credits'], 10000 - 1000 - 2000 - 500)

    def test_fractional_and_non_finite_squad_fail_closed_with_field_reason(self):
        for squad in (0.5, float('nan'), float('inf')):
            out = ne.extract(native_reusable(squad_fixture(squad)))
            self.assertEqual(out['reason'], 'malformed_value:originalCreditsToDrawSquad', repr(squad))
            self.assertIsNone(out['gross_credits'])
            self.assertIsNone(out['net_credits'])

    def test_boolean_squad_is_rejected(self):
        out = ne.extract(native_reusable(squad_fixture(True)))
        self.assertEqual(out['reason'], 'malformed_value:originalCreditsToDrawSquad')

    def test_out_of_range_squad_is_rejected(self):
        out = ne.extract(native_reusable(squad_fixture(2 ** 60)))
        self.assertEqual(out['reason'], 'malformed_value:originalCreditsToDrawSquad')

    def test_strict_fields_keep_rejecting_float_values(self):
        personal = NativePersonal(six(base={'credits': 10000.0, 'originalCreditsToDraw': 0,
                                            'originalCreditsToDrawSquad': 0},
                                      additional=standard_values()[1]))
        self.assertEqual(ne.extract(native_reusable(personal))['reason'], 'malformed_value:credits')
        base, additional = standard_values(repair=-1000.0)
        personal = NativePersonal(six(base=dict(base, originalCreditsToDrawSquad=0), additional=additional))
        self.assertEqual(ne.extract(native_reusable(personal))['reason'], 'malformed_value:autoRepairCost')

    def test_positive_expense_sign_and_negative_gross_are_still_rejected(self):
        base, additional = standard_values(repair=5)
        self.assertEqual(ne.extract(native_reusable(NativePersonal(six(base=base, additional=additional))))['reason'],
                         'expense_sign')
        base, additional = standard_values(credits=-5)
        self.assertEqual(ne.extract(native_reusable(NativePersonal(six(base=base, additional=additional))))['reason'],
                         'gross_negative')


class AppliedVariantsWithIntegralFloatSquad(unittest.TestCase):
    def test_standard_basic_and_plus_reconstruct_with_float_squad(self):
        cases = ((dict(), 'standard'),
                 (dict(premium=True, plus=False), 'premium_basic'),
                 (dict(premium=True, plus=True), 'premium_plus'))
        for flags, expected in cases:
            out = ne.extract(native_reusable(squad_fixture(-0.0, **flags)))
            self.assertEqual(out['variant'], expected)
            self.assertEqual(out['status'], 'ok', expected)
            self.assertEqual(out['gross_credits'], 10000, expected)


class VariantPreservation(unittest.TestCase):
    def test_variant_survives_a_gross_validation_failure(self):
        cases = ((dict(), 'standard'),
                 (dict(premium=True, plus=False), 'premium_basic'),
                 (dict(premium=True, plus=True), 'premium_plus'))
        for flags, expected in cases:
            out = ne.extract(native_reusable(squad_fixture(0.5, **flags)))
            self.assertEqual(out['variant'], expected)
            self.assertEqual(out['reason'], 'malformed_value:originalCreditsToDrawSquad')
            self.assertIsNone(out['gross_credits'])

    def test_wot_plus_flag_is_kept_on_failure(self):
        personal = squad_fixture(0.5)
        personal.isWotPlus = True
        out = ne.extract(native_reusable(personal))
        self.assertIs(out['wot_plus'], True)

    def test_variant_survives_missing_native_records(self):
        personal = NativePersonal(None)
        out = ne.extract(native_reusable(personal))
        self.assertEqual(out['variant'], 'standard')
        self.assertEqual(out['reason'], 'missing_native_records')


class ExpenseMismatchContract(unittest.TestCase):
    def normalized_row(self, personal, changes=None):
        raw = result(1)
        bound = NativeReusable(raw, personal)
        row = dict(adapter().normalize(bound, Controller(Bundle(raw, bound)), ('NA', '7'), NOW))
        row.update(changes or {})
        return models.battle(row), bound

    def test_conflict_withholds_gross_and_no_derived_result_is_produced(self):
        row, reusable = self.normalized_row(squad_fixture(-0.0),
                                            {'repair_cost': 0, 'ammunition_cost': 1900,
                                             'consumables_cost': 500})
        updated, outcome = ne.enrich(row, reusable)
        self.assertEqual(outcome.split()[0], 'expense_mismatch')
        self.assertIsNone(updated['gross_credits'])
        self.assertEqual(updated['ammunition_cost'], 1900)
        view = finance.battle_finance(updated)
        self.assertIsNone(view['effective_net'])
        self.assertIsNone(view['net_source'])
        self.assertEqual(view['reconciliation'], 'unavailable')

    def test_agreeing_expenses_store_gross_and_derive_net(self):
        row, reusable = self.normalized_row(squad_fixture(-0.0),
                                            {'repair_cost': None, 'ammunition_cost': None,
                                             'consumables_cost': None})
        updated, outcome = ne.enrich(row, reusable)
        self.assertEqual(outcome.split()[0], 'ok')
        self.assertEqual(updated['gross_credits'], 10000)
        self.assertIsNone(updated['net_credits'])
        view = finance.battle_finance(updated)
        self.assertEqual(view['net_source'], 'derived')
        self.assertEqual(view['effective_net'], 6500)


class Phase12DFixtureExpectation(unittest.TestCase):
    """Synthetic fixture stating the owner's latest native report. Expectations only; not recovered runtime values."""

    def build(self):
        base = {'credits': 73441, 'originalCreditsToDraw': 0}
        base_leaf = Leaf(base)
        base_leaf._records['originalCreditsToDrawSquad'] = Coefficient(-0.0)
        additional = {'autoRepairCost': -789, 'autoLoadCredits': -67200, 'autoEquipCredits': 0, 'piggyBank': 7344}
        premium = Leaf({'credits': 73441, 'originalCreditsToDraw': 0})
        premium._records['originalCreditsToDrawSquad'] = Coefficient(-0.0)
        tuple_ = (Iter(base_leaf), Iter(premium), Iter(Leaf({})), Iter(Leaf(additional)), Iter(Leaf({})),
                  Iter(Leaf({})))
        return NativePersonal(tuple_, premium=True, basic=True)

    def test_extraction_matches_the_expected_fixture_values(self):
        out = ne.extract(native_reusable(self.build()))
        self.assertEqual(out['status'], 'ok')
        self.assertEqual(out['variant'], 'premium_basic')
        self.assertEqual(out['gross_credits'], 73441)
        self.assertEqual((out['repair_cost'], out['ammunition_cost'], out['consumables_cost']), (789, 67200, 0))
        self.assertEqual(out['net_credits'], 5452)

    def test_persisted_row_derives_net_and_keeps_reserve_separate(self):
        raw = result(1)
        personal = self.build()
        reusable = NativeReusable(raw, personal)
        row = dict(adapter().normalize(reusable, Controller(Bundle(raw, reusable)), ('NA', '7'), NOW))
        row.update({'repair_cost': None, 'ammunition_cost': None, 'consumables_cost': None,
                    'reserve_credits': 7344})
        updated, outcome = ne.enrich(models.battle(row), reusable)
        self.assertEqual(outcome.split()[0], 'ok')
        self.assertEqual(updated['gross_credits'], 73441)
        self.assertEqual((updated['repair_cost'], updated['ammunition_cost'], updated['consumables_cost']),
                         (789, 67200, 0))
        self.assertEqual(updated['reserve_credits'], 7344)
        self.assertIsNone(updated['net_credits'])
        view = finance.battle_finance(updated)
        self.assertEqual(view['effective_net'], 5452)
        self.assertEqual(view['net_source'], 'derived')
        self.assertEqual(view['reserve'], 7344)
        self.assertEqual(view['total_expenses'], 67989)


if __name__ == '__main__':
    unittest.main()
