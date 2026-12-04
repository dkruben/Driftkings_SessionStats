# -*- coding: utf-8 -*-
"""WNX colour harmonization (Phase 18.8): nine discrete bands equal to the released Driftkings SettingsLab 0.1.10
resolver (source commit ca150d17988b97a50a999afc5bea45a7a8944e96, colors/tomato.json "wnx" and
common/utils/colorratting.getColor). DSS stays independent of SettingsLab: the reference below is a pinned copy of
its table and of the band loop, used only by this test."""
import copy
import math
import unittest

from driftkings_sessionstats.color_scale import scale as color_scale
from driftkings_sessionstats.view import contract

# (exclusive upper limit, colour) exactly as released; the last limit is a sentinel, not a reason to lose a colour.
DSL_WNX = [(200, '#981F1F'), (400, '#B63925'), (800, '#B06611'), (1200, '#917F08'), (1600, '#47820D'),
           (1800, '#177844'), (2200, '#1E6594'), (2800, '#542A98'), (99999, '#471A74')]
DSL_NOCOLOR = '#CCCCCC'
WN8_RATING_10 = [(0, '#930D0D'), (300, '#CD3333'), (450, '#CC7A00'), (650, '#CCB800'), (900, '#849B24'),
                 (1200, '#60B43C'), (1600, '#4099BF'), (2000, '#3972C6'), (2450, '#B15DE0'), (2900, '#D042F3')]


def dsl_color(value):
    """The released getColor() loop for the wnx category."""
    if value is None:
        return DSL_NOCOLOR
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return DSL_NOCOLOR
    if math.isnan(value) or math.isinf(value):
        return DSL_NOCOLOR
    for limit, colour in DSL_WNX:
        if value < limit:
            return colour
    return DSL_WNX[-1][1]


def half_up(value):
    return math.floor(value + 0.5)


class WnxColourTests(unittest.TestCase):
    def setUp(self):
        self.cfg = color_scale.load(None)
        self.assertIsNotNone(self.cfg)

    def colour(self, value):
        return color_scale.classify('wnx', value, self.cfg)['color']

    def raw(self, value):
        return color_scale.classify_raw('wnx', value, self.cfg)['color']

    def test_the_nine_bands_and_exact_boundaries(self):
        table = [(0, '#981F1F'), (200, '#B63925'), (400, '#B06611'), (800, '#917F08'), (1200, '#47820D'),
                 (1600, '#177844'), (1800, '#1E6594'), (2200, '#542A98'), (2800, '#471A74')]
        for index, (lower, colour) in enumerate(table):
            self.assertEqual(self.raw(lower), colour, lower)               # inclusive lower bound
            self.assertEqual(self.colour(lower), colour, lower)
            if index:
                self.assertEqual(self.raw(lower - 0.0001), table[index - 1][1], lower)   # exclusive upper bound
                self.assertEqual(self.colour(lower - 1), table[index - 1][1], lower)
        self.assertEqual(len(self.cfg['scales']['wnx_9']), 9)

    def test_no_effective_upper_limit(self):
        for value in (2800, 5890, 99998.9, 99999, 100000, 1e9, 1e30, 10 ** 30):
            self.assertEqual(self.colour(value), '#471A74', value)
            self.assertEqual(self.raw(value), '#471A74', value)

    def test_zero_is_a_valid_rating_not_an_unavailable_one(self):
        self.assertEqual(self.colour(0), '#981F1F')
        self.assertEqual(self.colour(0.0), '#981F1F')
        self.assertIsNotNone(color_scale.classify('wnx', 0, self.cfg)['label'])
        self.assertIsNone(color_scale.classify('wnx', None, self.cfg)['label'])
        self.assertNotEqual(self.colour(0), self.colour(None))

    def test_negative_values_clamp_to_the_first_band_like_the_released_resolver(self):
        for value in (-0.001, -1, -250.5, -99999, -1e30):
            self.assertEqual(self.colour(value), '#981F1F', value)
            self.assertEqual(self.raw(value), '#981F1F', value)
            self.assertEqual(dsl_color(value), '#981F1F')
        # WN8 is unchanged: a negative WN8 stays unavailable (not clamped).
        self.assertIsNone(color_scale.classify_raw('wn8', -1, self.cfg)['label'])

    def test_unavailable_missing_and_invalid_values_use_the_neutral_colour(self):
        for value in (None, float('nan'), float('inf'), float('-inf'), True, False, 'abc', '', [], {}, 10 ** 400):
            result = color_scale.classify('wnx', value, self.cfg)
            self.assertEqual(result['color'], '#CCCCCC', repr(value))
            self.assertIsNone(result['label'])
        # the global unavailable colour (used by other metrics and finance) is untouched
        self.assertEqual(self.cfg['unavailable_color'], '#77776F')
        self.assertEqual(color_scale.classify('wn8', None, self.cfg)['color'], '#77776F')
        self.assertEqual(color_scale.palette(self.cfg)['unavailable'], '#77776F')

    def test_equals_the_released_resolver_over_a_broad_deterministic_range(self):
        checked = 0
        for value in range(-300, 6001):                                    # every whole number
            self.assertEqual(self.raw(value), dsl_color(value), value)
            self.assertEqual(self.colour(value), dsl_color(value), value)
            checked += 1
        for boundary in (200, 400, 800, 1200, 1600, 1800, 2200, 2800):     # both sides of every boundary
            for delta in (-1e-9, -0.25, 0, 0.25, 1e-9):
                self.assertEqual(self.raw(boundary + delta), dsl_color(boundary + delta), (boundary, delta))
        for value in (7, 70000, 99998, 99999, 100001, 1e6, 1e12, 1e30, 1e300):
            self.assertEqual(self.colour(value), dsl_color(value), value)
        self.assertGreater(checked, 6000)

    def test_fractional_values_are_classified_as_displayed(self):
        # The panel shows WNX as a whole number (Math.round), and the existing DSS contract classifies the displayed
        # value, so a number shown as 1800 is never painted as 1799. The released resolver sees exact values; the two
        # agree for every whole number, and for fractions DSS equals the resolver at the displayed integer.
        for value in (1861.2, 2306.4, 2618.55, 2618.4999, 1799.4, 1799.5, 1799.6, 2799.5, 199.5, 399.49, 0.4, 0.5):
            self.assertEqual(self.colour(value), dsl_color(half_up(value)), value)
            self.assertEqual(self.raw(value), dsl_color(value), value)    # exact classification equals the released one

    def test_accepted_phase_18_7_values(self):
        expected = {1861: '#1E6594', 2306: '#542A98', 2618.55: '#542A98', 2619: '#542A98',
                    3099: '#471A74', 3115: '#471A74', 5890: '#471A74'}
        for value, colour in expected.items():
            self.assertEqual(self.colour(value), colour, value)
            self.assertEqual(self.colour(value), dsl_color(value), value)

    def test_wn8_colours_and_labels_are_unchanged(self):
        for value in range(0, 4001):
            expected = [colour for lower, colour in WN8_RATING_10 if value >= lower][-1]
            self.assertEqual(color_scale.classify('wn8', value, self.cfg)['color'], expected, value)
        self.assertEqual(self.cfg['scales']['rating_10'][0][2], '#930D0D')
        self.assertEqual([band[2] for band in self.cfg['scales']['rating_10']], [c for _, c in WN8_RATING_10])

    def test_every_consumer_receives_the_same_wnx_class(self):
        # Overview and footer (summary), Vehicles rows (item summary) and History rows (item) all come from annotate.
        value = 2618.55
        payload = {'summary': {'wn8': {'value': 2009.0}, 'wnx': {'value': value}},
                   'page': {'items': [{'summary': {'wn8': {'value': 2009.0}, 'wnx': {'value': value}}},
                                      {'wn8': {'value': 2009.0}, 'wnx': {'value': value}}]}}
        color_scale.annotate(payload, self.cfg)
        classes = [payload['summary']['classes']['wnx'], payload['page']['items'][0]['summary']['classes']['wnx'],
                   payload['page']['items'][1]['classes']['wnx']]
        for item in classes:
            self.assertEqual(item['color'], '#542A98')
        self.assertEqual(classes[0], classes[1])
        self.assertEqual(classes[1], classes[2])
        self.assertEqual(payload['summary']['classes']['wn8']['color'], '#3972C6')
        empty = {'summary': {'wn8': {'value': None}, 'wnx': {'value': None}}}
        color_scale.annotate(empty, self.cfg)
        self.assertEqual(empty['summary']['classes']['wnx']['color'], '#CCCCCC')
        self.assertEqual(empty['summary']['classes']['wn8']['color'], '#77776F')

    def test_configuration_validation(self):
        doc = color_scale._read_json(self._default_path())
        self.assertIsNotNone(color_scale.parse(doc))
        bad = copy.deepcopy(doc)
        bad['metric_unavailable_colors'] = {'wnx': 'grey'}
        with self.assertRaises(color_scale.ConfigError):
            color_scale.parse(bad)
        bad = copy.deepcopy(doc)
        bad['metric_unavailable_colors'] = {'mystery': '#123456'}
        with self.assertRaises(color_scale.ConfigError):
            color_scale.parse(bad)
        old_style = copy.deepcopy(doc)
        del old_style['metric_unavailable_colors']                           # older local overrides stay valid
        cfg = color_scale.parse(old_style)
        self.assertEqual(color_scale.classify('wnx', None, cfg)['color'], '#77776F')

    @staticmethod
    def _default_path():
        import os
        path = os.path.join(os.path.dirname(color_scale.__file__), 'colors_default.json')
        if not os.path.isfile(path):
            raise unittest.SkipTest('workspace colour JSON not present (packaged layout)')
        return path


if __name__ == '__main__':
    unittest.main()
