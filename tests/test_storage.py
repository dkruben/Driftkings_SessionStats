import os
import shutil
import tempfile
import threading
import unittest

from driftkings_sessionstats.data import storage
from fixtures import NOW, record


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-test-')
        self.addCleanup(shutil.rmtree, self.root)
        self.history = storage.History(self.root, 'NA', '7')

    def test_first_load_restart_and_partition(self):
        self.assertEqual(self.history.load(), [])
        self.assertEqual(self.history.upsert(record()), 'inserted')
        other_account = storage.History(self.root, 'NA', 8)
        other_realm = storage.History(self.root, 'EU', 7)
        self.assertEqual(other_account.upsert(record(account_id=8)), 'inserted')
        self.assertEqual(other_realm.upsert(record(realm='EU')), 'inserted')
        self.assertEqual(storage.History(self.root, 'NA', 7).upsert(record()), 'duplicate')
        for history in (self.history, other_account, other_realm):
            self.assertEqual(len(history.load()), 1)
        with self.assertRaises(ValueError):
            self.history.upsert(record(account_id=8))
        for path in ('../8', '5:stream', '0007', '7\n'):
            with self.assertRaises(ValueError):
                storage.History(self.root, 'NA', path)

    def test_enrichment_correction_and_transaction_rollback(self):
        self.history.upsert(record(damage_received=None, base_xp=None))
        self.assertEqual(self.history.upsert(record(damage_received=0)), 'enriched')
        self.assertEqual(self.history.upsert(record(damage_received=None)), 'duplicate')
        with self.assertRaises(storage.ResultConflict):
            self.history.upsert_many([record(2), record(damage_received=12)])
        self.assertEqual(len(self.history.load()), 1)
        self.assertEqual(self.history.upsert(record(damage_received=12), correction=True), 'corrected')
        self.assertEqual(self.history.load()[0]['damage_received'], 12)
        with self.assertRaises(storage.ResultConflict):
            self.history.upsert(record(vehicle_id='2'), correction=True)
        enriched = record(damage_received=None, battle_ended_at=NOW+5, result_received_at=NOW+9)
        self.assertEqual(self.history.upsert(enriched), 'enriched')
        self.assertEqual(self.history.load()[0]['result_received_at'], NOW+9)

    def test_corruption_preserved(self):
        # Schema 1 source corruption: seeded directly, because an upsert would migrate and activate first.
        storage._make_dir(os.path.dirname(self.history.path))
        row = record()
        corruptions = (b'{"battles":', b'{"schema_version":1,"schema_version":1}',
                       storage.encode({'schema_version':2,'battles':[]}),
                       storage.encode({'schema_version':1,'battles':[row,row]}))
        for raw in corruptions:
            with open(self.history.path, 'wb') as stream:
                stream.write(raw)
            with self.assertRaises(storage.CorruptData):
                self.history.load()
            with self.assertRaises(storage.CorruptData):
                self.history.upsert(record(2))
            with open(self.history.path, 'rb') as stream:
                self.assertEqual(stream.read(), raw)

    def test_failed_replace_preserves_old_file(self):
        self.history.upsert(record())
        original = storage._replace
        def fail(source, target):
            self.assertEqual(os.path.dirname(source), os.path.dirname(target))
            raise IOError('simulated replace failure')
        storage._replace = fail
        try:
            with self.assertRaises(IOError):
                self.history.upsert(record(2))
        finally:
            storage._replace = original
        self.assertEqual(self.history.load(), [record()])
        self.assertFalse(any(name.endswith('.tmp') for name in
                             os.listdir(os.path.dirname(self.history.path))))
        self.assertEqual(self.history.upsert(record(2)), 'inserted')

    def test_two_writers(self):
        errors = []
        def write(first):
            try:
                history = storage.History(self.root, 'NA', 7)
                history.upsert_many(record(i) for i in range(first, first+20))
            except Exception as error:
                errors.append(error)
        threads = [threading.Thread(target=write, args=(start,)) for start in (1, 11)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(self.history.load()), 30)

    def test_settings(self):
        settings = storage.Settings(self.root)
        self.assertEqual(settings.load(), {})
        settings.save({'period':'24h'})
        self.assertEqual(settings.load(), {'period':'24h'})
        with self.assertRaises(ValueError):
            settings.save({'value':float('nan')})
        self.assertEqual(settings.load(), {'period':'24h'})
