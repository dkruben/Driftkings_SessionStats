"""Phase 9C: WNX dataset normalization, snapshot identity and cache invalidation.

Official-shaped rows are synthetic representations of the documented schema (meta and data, with is_fallback).
Nothing is retrieved from the network and no published dataset is included."""
import os
import shutil
import tempfile
import unittest

from driftkings_sessionstats.view import dgi_ui
from driftkings_sessionstats.statistics import ratings
from driftkings_sessionstats.data import storage
from driftkings_sessionstats.core.collector import BattleCollector
from fixtures import NOW, record
from test_ui_provider import attach_owner

SOURCE = 'https://api.tomato.gg/api/wnx/wnx-expected-values.json'
POLICY = 'radio_track'


def official_document(rows, updated='2026-12-01T10:00:00.000Z'):
    """Synthetic representation of the documented shape: {"meta": {...}, "data": [row, ...]}."""
    return storage.encode({'meta': {'status': 'good', 'updated': updated}, 'data': rows})


def official_row(tank_id, fallback=False, **changes):
    row = {'tank_id': tank_id, 'expected_damage': 1000.0, 'expected_frags': 2.0,
           'expected_spots': 1.5, 'expected_assistance': 300.0, 'is_fallback': fallback}
    row.update(changes)
    return row


class NormalizationTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-wnx-norm-')
        self.addCleanup(shutil.rmtree, self.root)
        self.source = os.path.join(self.root, 'official.json')
        self.cache = ratings.ExpectedCache(self.root)

    def _write(self, raw):
        with open(self.source, 'wb') as stream:
            stream.write(raw)

    def _import(self, **overrides):
        arguments = dict(source=SOURCE, table_date='2026-12-01',
                         version='local-snapshot:2026-12-01T10:00:00Z:0123456789abcdef',
                         imported_on='2026-12-01', formula_version=ratings.WNX_FORMULA_VERSION,
                         assistance_definition='unspecified')
        arguments.update(overrides)
        return self.cache.import_file('wnx', self.source, **arguments)

    def test_official_shape_imports_and_counts_fallback_entries(self):
        self._write(official_document([official_row(1), official_row(33, fallback=True),
                                       official_row(49)]))
        doc = self._import()
        meta = doc['metadata']
        self.assertEqual(meta['valid_vehicles'], 3)
        self.assertEqual(meta['fallback_entries'], 1)
        self.assertEqual(meta['rejected_entries'], 0)
        self.assertEqual(doc['data']['33']['damage'], 1000.0)

    def test_publisher_timestamp_is_not_used_as_revision(self):
        self._write(official_document([official_row(1)], updated='2026-12-01T10:00:00.000Z'))
        with self.assertRaises(ValueError):
            # No revision supplied and none in the document: the import is refused, not inferred.
            self.cache.import_file('wnx', self.source, source=SOURCE, table_date='2026-12-01',
                                   imported_on='2026-12-01', formula_version=ratings.WNX_FORMULA_VERSION,
                                   assistance_definition='unspecified')

    def test_malformed_and_zero_entries_are_rejected_not_defaulted(self):
        self._write(official_document([official_row(1), official_row(2, expected_damage=0),
                                       official_row(3, expected_frags=None),
                                       official_row(4, expected_assistance=-5)]))
        doc = self._import()
        self.assertEqual(doc['metadata']['valid_vehicles'], 1)
        self.assertEqual(doc['metadata']['rejected_entries'], 3)
        self.assertNotIn('2', doc['data'])
        self.assertNotIn('3', doc['data'])

    def test_duplicate_identifiers_reject_the_import(self):
        self._write(official_document([official_row(1), official_row(1, expected_damage=900.0)]))
        with self.assertRaises(ValueError):
            self._import()
        self.assertIsNone(self.cache.load('wnx'))

    def test_unconfirmed_definition_is_represented_explicitly(self):
        self._write(official_document([official_row(1)]))
        doc = self._import(assistance_definition='unspecified')
        self.assertEqual(doc['metadata']['assistance_definition'], 'unspecified')
        with self.assertRaises(ValueError):
            ratings.wnx_table_for_policy(doc, POLICY)

    def test_precision_is_preserved(self):
        value = 558.9248800124321
        self._write(official_document([official_row(1, expected_damage=value)]))
        self.assertEqual(self._import()['data']['1']['damage'], value)


class SnapshotIdentityTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-wnx-snap-')
        self.addCleanup(shutil.rmtree, self.root)
        self.now = [NOW]
        self.collector = BattleCollector(self.root, None, None, None, lambda: False,
                                         lambda: self.now[0])
        self.addCleanup(self.collector.close)
        attach_owner(self.collector, self.root, 'NA', '7')
        self.history = storage.History(self.root, 'NA', 7)
        self.history.upsert_many([record(1, wnx_assistance=None), record(2, vehicle_id=2,
                                                                       wnx_assistance=None)])
        self.ui = dgi_ui.HangarUI(self.collector, lambda key: {'name': 'V' + key, 'tier': 8,
                                                              'class': 'heavyTank', 'icon': u'x'})
        self.addCleanup(self.ui.close)
        self.provider = self.ui.provider
        self.resets = {}
        self.source = os.path.join(self.root, 'official.json')
        self._saved_policy = ratings.SELECTED_WNX_POLICY
        self.addCleanup(setattr, ratings, 'SELECTED_WNX_POLICY', self._saved_policy)

    def _write(self, rows):
        with open(self.source, 'wb') as stream:
            stream.write(official_document(rows))

    def _import_wnx(self, version, definition=POLICY):
        self._write([official_row(1), official_row(2, expected_damage=1200.0)])
        self.provider.cache.import_file('wnx', self.source, source=SOURCE, table_date='2026-12-01',
                                        version=version, imported_on='2026-12-01',
                                        formula_version=ratings.WNX_FORMULA_VERSION,
                                        assistance_definition=definition)

    def _import_wn8(self, version):
        path = os.path.join(self.root, 'wn8.json')
        with open(path, 'wb') as stream:
            stream.write(storage.encode({'data': [dict(IDNum=i, expDamage=1000, expFrag=1, expSpot=1,
                                                       expDef=1, expWinRate=50) for i in (1, 2)]}))
        self.provider.cache.import_file('wn8', path, source='fixture', table_date='2026-11-26',
                                        version=version, imported_on='2026-11-30')

    def _request(self):
        return self.provider.request('overview', {'period': '7d'}, self.resets)

    def test_installed_dataset_enables_production_wnx_under_the_selected_policy(self):
        self._import_wnx('2026-12-01')
        result = self._request()
        self.assertEqual(result['ratings']['wnx'], 'available')
        self.assertEqual(result['summary']['wnx']['eligible_battles'], 2)
        self.assertEqual(result['summary']['wnx']['coverage'], 1.)
        self.assertIsNotNone(result['summary']['wnx']['value'])

    def test_missing_dataset_leaves_wnx_unavailable(self):
        result = self._request()
        self.assertEqual(result['ratings']['wnx'], 'missing')
        self.assertIsNone(result['summary']['wnx']['value'])
        self.assertEqual(result['summary']['wnx']['eligible_battles'], 0)

    def test_dataset_with_another_assistance_definition_is_incompatible(self):
        self._import_wnx('2026-12-01', definition='radio_track_stun')
        result = self._request()
        self.assertEqual(result['ratings']['wnx'], 'incompatible')
        self.assertIsNone(result['summary']['wnx']['value'])

    def test_dataset_for_another_formula_is_incompatible(self):
        self._import_wnx('2026-12-01')
        document = self.provider.cache.load('wnx')
        document['metadata']['formula_version'] = 'other-formula'
        with open(self.provider.cache._path('wnx'), 'wb') as stream:
            stream.write(storage.encode(document))
        self.assertEqual(self._request()['ratings']['wnx'], 'incompatible')

    def test_corrupt_wnx_dataset_fails_closed(self):
        self._import_wnx('2026-12-01')
        with open(self.provider.cache._path('wnx'), 'wb') as stream:
            stream.write(b'{')
        result = self._request()
        self.assertIsNone(result['summary']['wnx']['value'])
        self.assertEqual(self.provider._identity[1], 'invalid')

    def test_wnx_revision_change_changes_the_cache_key(self):
        self._import_wnx('2026-12-01')
        self._request()
        first = self.provider._cache_key('overview', '7d', {})
        self._import_wnx('2026-12-02')
        self._request()
        second = self.provider._cache_key('overview', '7d', {})
        self.assertNotEqual(first, second)

    def test_policy_identity_change_changes_the_cache_key(self):
        self._import_wnx('2026-12-01')
        self._request()
        first = self.provider._cache_key('overview', '7d', {})
        ratings.SELECTED_WNX_POLICY = 'radio_track_stun'
        self.provider._rating_status = None  # forces the identity to be recomputed under the new policy
        self._request()
        second = self.provider._cache_key('overview', '7d', {})
        self.assertNotEqual(first, second)

    def test_wn8_revision_change_changes_the_cache_key_and_preserves_wn8(self):
        self._import_wn8('2026-11-26')
        first_result = self._request()
        first = self.provider._cache_key('overview', '7d', {})
        self._import_wn8('2026-11-27')
        second_result = self._request()
        second = self.provider._cache_key('overview', '7d', {})
        self.assertNotEqual(first, second)
        self.assertEqual(second_result['summary']['wn8']['eligible_battles'],
                         first_result['summary']['wn8']['eligible_battles'])

    def _identity_for(self, rows, **metadata):
        self._write(rows)
        arguments = dict(source=SOURCE, table_date='2026-12-01', version='2026-12-01',
                         imported_on='2026-12-01', formula_version=ratings.WNX_FORMULA_VERSION,
                         assistance_definition=POLICY)
        arguments.update(metadata)
        self.provider.cache.import_file('wnx', self.source, **arguments)
        self._request()
        return self.provider._identity[1]

    def test_w1_metadata_only_changes_keep_the_semantic_identity(self):
        rows = [official_row(1), official_row(2, expected_damage=1200.0)]
        base = self._identity_for(rows)
        self.assertIsNotNone(base)
        self.assertEqual(base, self._identity_for(rows, version='2026-12-09', imported_on='2026-12-09',
                                                  source='https://mirror.example.test/wnx'))
        # Fallback provenance and response ordering are not calculation data.
        flagged = [official_row(2, expected_damage=1200.0, fallback=True), official_row(1)]
        self.assertEqual(base, self._identity_for(flagged, version='2026-12-10'))

    def test_w1_changed_values_removed_entries_and_formula_change_the_identity(self):
        rows = [official_row(1), official_row(2, expected_damage=1200.0)]
        base = self._identity_for(rows)
        self.assertNotEqual(base, self._identity_for([official_row(1), official_row(
            2, expected_damage=1201.0)]))
        self.assertNotEqual(base, self._identity_for([official_row(1)]))
        self.assertNotEqual(base, self._identity_for(rows, formula_version='other-formula'))

    def test_w1_tampered_normalized_table_is_rejected_not_reused(self):
        rows = [official_row(1), official_row(2, expected_damage=1200.0)]
        self._identity_for(rows)
        path = self.provider.cache._path('wnx')
        with open(path, 'rb') as stream:
            document = storage.decode(stream.read())
        document['data']['1']['damage'] += 1.0
        with open(path, 'wb') as stream:
            stream.write(storage.encode(document))
        result = self._request()
        self.assertEqual(self.provider._identity[1], 'invalid')
        self.assertIsNone(result['summary']['wnx']['value'])

    def test_unchanged_inputs_keep_the_same_key(self):
        self._import_wnx('2026-12-01')
        self._request()
        first = self.provider._cache_key('overview', '7d', {})
        self._request()
        self.assertEqual(first, self.provider._cache_key('overview', '7d', {}))


if __name__ == '__main__':
    unittest.main()
