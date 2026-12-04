# -*- coding: utf-8 -*-
"""Rating classification: boundaries, displayed precision, unavailable values, configuration fallback."""
import copy
import json
import os
import shutil
import tempfile
import unittest

from driftkings_sessionstats.color_scale import scale as color_scale
from driftkings_sessionstats.view import contract
from driftkings_sessionstats.data import storage

UNAVAILABLE = '#77776F'


import contextlib
import unittest as _unittest


@contextlib.contextmanager
def _workspace_default():
    """The workspace colour JSON. Packaged archives ship only the compiled default, so the test is skipped there."""
    path = os.path.join(os.path.dirname(color_scale.__file__), 'colors_default.json')
    if not os.path.isfile(path):
        raise _unittest.SkipTest('workspace colour JSON not present (packaged layout ships the compiled default)')
    with open(path, 'rb') as handle:
        yield handle


def default_config():
    cfg = color_scale.load(None)
    assert cfg is not None
    return cfg


def raw_document():
    with _workspace_default() as handle:
        return json.loads(handle.read().decode('utf-8'))


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.cfg = default_config()

    def label(self, metric, value, raw=False):
        if raw:
            return color_scale.classify_raw(metric, value, self.cfg)['label']
        return color_scale.classify(metric, value, self.cfg)['label']

    def test_wn8_inclusive_lower_boundaries_exact_values(self):
        self.assertEqual(self.label('wn8', 299.99, raw=True), 'Very Bad')
        self.assertEqual(self.label('wn8', 300, raw=True), 'Bad')
        self.assertEqual(self.label('wn8', 1999.99, raw=True), 'Very Good')
        self.assertEqual(self.label('wn8', 2000, raw=True), 'Great')
        self.assertEqual(self.label('wn8', 2900, raw=True), 'Super Unicum')

    def test_displayed_precision_moves_values_to_the_band_they_show(self):
        # 299.6 is displayed as 300, so it must present as Bad, never as a lower band.
        self.assertEqual(self.label('wn8', 299.6), 'Bad')
        self.assertEqual(self.label('wn8', 299.4), 'Very Bad')
        self.assertEqual(self.label('wn8', 3745.0509), 'Super Unicum')
        self.assertEqual(self.label('wn8', 2009), 'Great')

    def test_win_rate_zero_is_lowest_band_not_unavailable(self):
        result = color_scale.classify('win_rate', 0.0, self.cfg)
        self.assertEqual(result['label'], 'Very Bad')
        self.assertEqual(result['color'], '#930D0D')

    def test_win_rate_fixture_and_bands(self):
        self.assertEqual(color_scale.classify('win_rate', 25.0, self.cfg)['color'], '#930D0D')
        self.assertEqual(self.label('win_rate', 46, raw=True), 'Bad')
        self.assertEqual(self.label('win_rate', 45.99, raw=True), 'Very Bad')
        self.assertEqual(self.label('win_rate', 56, raw=True), 'Great')
        self.assertEqual(self.label('win_rate', 55.96), 'Great')  # displayed 56.0

    def test_ratio_fixtures_and_displayed_precision(self):
        self.assertEqual(color_scale.classify('damage_ratio', 2.04, self.cfg)['color'], '#D042F3')
        self.assertEqual(color_scale.classify('kill_death_ratio', 1.71, self.cfg)['color'], '#02C9B3')
        self.assertEqual(self.label('damage_ratio', 0.5, raw=True), 'Below Average')
        self.assertEqual(self.label('damage_ratio', 0.4999, raw=True), 'Very Bad')
        self.assertEqual(self.label('damage_ratio', 0.4999), 'Below Average')  # displayed 0.50

    def test_unavailable_and_invalid_values_are_neutral(self):
        for value in (None, float('nan'), float('inf'), float('-inf'), 'x', True, [1]):
            result = color_scale.classify('wn8', value, self.cfg)
            self.assertIsNone(result['label'])
            self.assertEqual(result['color'], UNAVAILABLE)
        self.assertIsNone(color_scale.classify('win_rate', 101, self.cfg)['label'])
        self.assertIsNone(color_scale.classify('win_rate', -1, self.cfg)['label'])

    def test_wnx_has_its_own_nine_band_scale_and_wn8_keeps_rating_10(self):
        self.assertEqual(self.cfg['metrics']['wnx'], 'wnx_9')
        self.assertEqual(self.cfg['metrics']['wn8'], 'rating_10')
        self.assertEqual(len(self.cfg['scales']['wnx_9']), 9)
        self.assertEqual(self.label('wnx', 2009), 'Very Good')
        self.assertEqual(self.label('wn8', 2009), 'Great')


class AnnotateTests(unittest.TestCase):
    def setUp(self):
        self.cfg = default_config()

    def fixture_summary(self):
        return {'battles': 8, 'victories': 2, 'defeats': 6, 'win_rate': 25.0, 'damage_ratio': 2.04,
                'kill_death_ratio': 1.71, 'wn8': {'value': 2009.0, 'eligible_battles': 8, 'total_battles': 8},
                'wnx': {'value': None, 'eligible_battles': 0, 'total_battles': 8}}

    def test_fixture_7d_colours(self):
        payload = color_scale.annotate({'summary': self.fixture_summary()}, self.cfg)
        classes = payload['summary']['classes']
        self.assertEqual(classes['win_rate']['color'], '#930D0D')
        self.assertEqual(classes['wn8']['color'], '#3972C6')
        self.assertEqual(classes['damage_ratio']['color'], '#D042F3')
        self.assertEqual(classes['kill_death_ratio']['color'], '#02C9B3')
        self.assertEqual(classes['wnx']['color'], '#CCCCCC')   # unavailable WNX has its own neutral colour

    def test_individual_battle_wn8_fixtures(self):
        expected = [(2999, 'Super Unicum'), (2616, 'Unicum'), (742, 'Average'), (3745, 'Super Unicum'),
                    (3332, 'Super Unicum'), (3704, 'Super Unicum'), (404, 'Bad'), (228, 'Very Bad')]
        items = [{'wn8': {'value': float(value)}, 'wnx': {'value': None}} for value, _label in expected]
        payload = color_scale.annotate({'page': {'items': items}}, self.cfg)
        labels = [item['classes']['wn8']['label'] for item in payload['page']['items']]
        self.assertEqual([str(label) for label in labels], [label for _value, label in expected])

    def test_palette_contains_results_and_interface_only(self):
        palette = color_scale.palette(self.cfg)
        self.assertEqual(palette['results']['victory'], '#91BD70')
        self.assertEqual(palette['results']['defeat'], '#CE766B')
        self.assertEqual(palette['results']['draw'], '#B4B2A7')
        self.assertEqual(palette['unavailable'], UNAVAILABLE)
        self.assertEqual(palette['interface']['accent'], '#D98219')

    def test_no_configuration_leaves_payloads_unannotated(self):
        payload = color_scale.annotate({'summary': self.fixture_summary()}, None)
        self.assertNotIn('classes', payload['summary'])

    def test_envelope_budget_with_a_full_annotated_page(self):
        items = []
        for index in range(50):
            items.append({'arena_id': str(1000000000 + index), 'wn8': {'value': 1500.0 + index},
                          'wnx': {'value': None}, 'vehicle_id': '23041', 'damage_dealt': 1234})
        payload = color_scale.annotate({'page': {'total': 50, 'offset': 0, 'next_offset': None,
                                                 'items': items}}, self.cfg)
        payload['colors'] = color_scale.palette(self.cfg)
        encoded = storage.encode(payload)
        self.assertLess(len(encoded), contract.MAX_PAYLOAD)
        self.assertLess(len(encoded) + 512, 64 * 1024, 'DGI envelope headroom')


class ValidationTests(unittest.TestCase):
    def document(self):
        return copy.deepcopy(raw_document())

    def assertInvalid(self, doc):
        with self.assertRaises(color_scale.ConfigError):
            color_scale.parse(doc)

    def test_default_document_is_valid(self):
        self.assertIsNotNone(color_scale.parse(raw_document()))

    def test_unknown_top_level_field_is_ignored(self):
        doc = self.document()
        doc['future_field'] = {'anything': 1}
        self.assertIsNotNone(color_scale.parse(doc))

    def test_rejects_schema_and_structure_errors(self):
        doc = self.document()
        doc['schema_version'] = 2
        self.assertInvalid(doc)
        self.assertInvalid([])
        doc = self.document()
        del doc['interface']
        self.assertInvalid(doc)

    def test_rejects_unordered_and_duplicate_thresholds(self):
        doc = self.document()
        doc['scales']['rating_10'][3][0] = 100
        self.assertInvalid(doc)
        doc = self.document()
        doc['scales']['rating_10'][2][0] = 300
        self.assertInvalid(doc)

    def test_rejects_bad_colours_and_non_finite_boundaries(self):
        doc = self.document()
        doc['scales']['rating_10'][0][2] = 'red'
        self.assertInvalid(doc)
        doc = self.document()
        doc['unavailable_color'] = '#GG0000'
        self.assertInvalid(doc)
        doc = self.document()
        doc['scales']['rating_10'][1][0] = float('nan')
        self.assertInvalid(doc)

    def test_rejects_first_boundary_not_zero_and_win_rate_out_of_range(self):
        doc = self.document()
        doc['scales']['rating_10'][0][0] = 1
        self.assertInvalid(doc)
        doc = self.document()
        doc['scales']['win_rate'][-1][0] = 150
        self.assertInvalid(doc)

    def test_rejects_missing_and_unknown_metric_identifiers(self):
        doc = self.document()
        del doc['metrics']['wnx']
        self.assertInvalid(doc)
        doc = self.document()
        doc['metrics']['mystery'] = 'rating_10'
        self.assertInvalid(doc)

    def test_rejects_missing_result_or_interface_colours(self):
        doc = self.document()
        del doc['result_colors']['draw']
        self.assertInvalid(doc)
        doc = self.document()
        del doc['interface']['accent']
        self.assertInvalid(doc)


class LoadingTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-colors-')
        os.makedirs(os.path.join(self.root, 'config'))
        self.path = os.path.join(self.root, 'config', 'colors.json')

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def write(self, text):
        with open(self.path, 'wb') as handle:
            handle.write(text.encode('utf-8'))

    def test_missing_override_uses_packaged_default(self):
        cfg = color_scale.load(self.root)
        self.assertEqual(cfg['unavailable_color'], UNAVAILABLE)

    def test_valid_local_override_replaces_the_default_entirely(self):
        doc = raw_document()
        doc['unavailable_color'] = '#123456'
        self.write(json.dumps(doc))
        self.assertEqual(color_scale.load(self.root)['unavailable_color'], '#123456')

    def test_malformed_json_falls_back_and_is_not_rewritten(self):
        text = '{ this is not json'
        self.write(text)
        cfg = color_scale.load(self.root)
        self.assertEqual(cfg['unavailable_color'], UNAVAILABLE)
        with open(self.path, 'rb') as handle:
            self.assertEqual(handle.read().decode('utf-8'), text)

    def test_invalid_override_falls_back_to_default(self):
        doc = raw_document()
        doc['scales']['rating_10'][1][0] = 0
        self.write(json.dumps(doc))
        self.assertEqual(color_scale.load(self.root)['unavailable_color'], UNAVAILABLE)

    def test_missing_default_disables_classification_without_failing(self):
        original = color_scale._read_default

        def unavailable():
            raise IOError('missing')
        color_scale._read_default = unavailable
        try:
            self.assertIsNone(color_scale.load(None))
            self.assertIsNone(color_scale.load(self.root))
        finally:
            color_scale._read_default = original
        self.assertIsNone(color_scale.annotate({'summary': {'wn8': {'value': 1}}}, None).get('classes'))

    def test_loading_without_a_root_uses_defaults(self):
        self.assertEqual(color_scale.load(None)['result_colors']['victory'], '#91BD70')


if __name__ == '__main__':
    unittest.main()


class EmbeddedLoaderTests(unittest.TestCase):
    """Reproduces the client: no data file next to the module, the default comes from the compiled module."""

    def setUp(self):
        import sys
        import types
        self.sys = sys
        self.original = color_scale.DEFAULT_FILE
        self.module_name = color_scale.__name__.rsplit('.', 1)[0] + '.colors_default'
        self.previous = sys.modules.get(self.module_name)
        module = types.ModuleType(self.module_name)
        with _workspace_default() as handle:
            module.TEXT = handle.read().decode('utf-8')
        sys.modules[self.module_name] = module
        color_scale.DEFAULT_FILE = 'colors_default.not-present'

    def tearDown(self):
        color_scale.DEFAULT_FILE = self.original
        if self.previous is None:
            self.sys.modules.pop(self.module_name, None)
        else:
            self.sys.modules[self.module_name] = self.previous

    def test_embedded_default_loads_and_classifies_the_fixtures(self):
        cfg = color_scale.load(None)
        self.assertIsNotNone(cfg)
        self.assertEqual(color_scale.classify('win_rate', 25.0, cfg)['color'], '#930D0D')
        self.assertEqual(color_scale.classify('wn8', 2009, cfg)['color'], '#3972C6')
        self.assertEqual(color_scale.classify('damage_ratio', 2.04, cfg)['color'], '#D042F3')
        self.assertEqual(color_scale.classify('kill_death_ratio', 1.71, cfg)['color'], '#02C9B3')
        self.assertEqual(color_scale.classify('wnx', None, cfg)['color'], '#CCCCCC')

    def test_embedded_default_matches_the_workspace_json(self):
        with _workspace_default() as handle:
            expected = json.loads(handle.read().decode('utf-8'))
        document, origin = color_scale._read_default()
        self.assertEqual(origin, 'embedded module')
        self.assertEqual(document, expected)

    def test_history_fixtures_through_the_embedded_default(self):
        cfg = color_scale.load(None)
        expected = [(2999, '#D042F3'), (2616, '#B15DE0'), (742, '#CCB800'), (3745, '#D042F3'),
                    (3332, '#D042F3'), (3704, '#D042F3'), (404, '#CD3333'), (228, '#930D0D')]
        for value, colour in expected:
            self.assertEqual(color_scale.classify('wn8', value, cfg)['color'], colour, value)


class DiagnosticsAndFallbackTests(unittest.TestCase):
    def setUp(self):
        self.logged = []
        self.original_log = color_scale.LOG

        class Capture(object):
            def __init__(self, sink):
                self.sink = sink

            def info(self, message, *args):
                self.sink.append(('info', message % args))

            def warning(self, message, *args):
                self.sink.append(('warning', message % args))
        color_scale.LOG = Capture(self.logged)

    def tearDown(self):
        color_scale.LOG = self.original_log

    def test_successful_default_load_reports_source_scale_and_bands_once(self):
        cfg = color_scale.load(None)
        self.assertIsNotNone(cfg)
        infos = [text for level, text in self.logged if level == 'info']
        self.assertEqual(len(infos), 1)
        self.assertIn('classification=enabled', infos[0])
        self.assertIn('source=packaged default', infos[0])
        self.assertIn('bands=35', infos[0])

    def test_failed_default_is_visible_in_the_log_and_disables_classification(self):
        original = color_scale._read_default

        def broken():
            raise IOError('missing')
        color_scale._read_default = broken
        try:
            self.assertIsNone(color_scale.load(None))
        finally:
            color_scale._read_default = original
        warnings = [text for level, text in self.logged if level == 'warning']
        self.assertEqual(len(warnings), 1)
        self.assertIn('classification disabled', warnings[0])

    def test_malformed_override_is_logged_and_never_rewritten(self):
        root = tempfile.mkdtemp(prefix='dss-colors-log-')
        try:
            os.makedirs(os.path.join(root, 'config'))
            path = os.path.join(root, 'config', 'colors.json')
            with open(path, 'wb') as handle:
                handle.write(b'{ broken')
            cfg = color_scale.load(root)
            self.assertIsNotNone(cfg)
            self.assertTrue(any(level == 'warning' and 'override ignored' in text for level, text in self.logged))
            with open(path, 'rb') as handle:
                self.assertEqual(handle.read(), b'{ broken')
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_missing_classification_keeps_numbers_and_the_semantic_colours_present(self):
        payload = color_scale.annotate({'summary': {'battles': 8, 'win_rate': 25.0, 'wn8': {'value': 2009.0}}}, None)
        self.assertEqual(payload['summary']['win_rate'], 25.0)
        self.assertEqual(payload['summary']['wn8']['value'], 2009.0)
        self.assertNotIn('classes', payload['summary'])

    def test_annotation_never_changes_numeric_values(self):
        cfg = default_config()
        summary = {'battles': 8, 'win_rate': 25.0, 'damage_ratio': 2.04, 'kill_death_ratio': 1.71,
                   'wn8': {'value': 2009.0, 'eligible_battles': 8, 'total_battles': 8}, 'wnx': {'value': None}}
        before = json.loads(json.dumps(summary))
        color_scale.annotate({'summary': summary}, cfg)
        for key in before:
            if key != 'classes':
                self.assertEqual(summary[key], before[key], key)

    def test_serialized_annotated_card_and_full_page_stay_within_transport_budget(self):
        cfg = default_config()
        card = color_scale.annotate({'summary': {'battles': 8, 'win_rate': 25.0,
                                                  'wn8': {'value': 2009.0}}}, cfg)
        card['colors'] = color_scale.palette(cfg)
        self.assertLess(len(storage.encode(card)), 64 * 1024)
        self.assertEqual(color_scale.palette(cfg)['results']['victory'], '#91BD70')
