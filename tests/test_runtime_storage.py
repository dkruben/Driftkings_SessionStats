"""Runtime compatibility and Windows 2.7 publication recovery."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from driftkings_sessionstats.data import partitioned, storage
from fixtures import NOW, record


class RestrictedImportsTests(unittest.TestCase):
    def test_native_startup_with_ctypes_or_extension_blocked(self):
        script = """
import sys, unittest
try:
    import builtins
except ImportError:
    import __builtin__ as builtins
original = builtins.__import__
blocked = sys.argv[1]
def guarded(name, *args, **kwargs):
    if name == blocked:
        raise ImportError('isolated runtime: ' + name)
    return original(name, *args, **kwargs)
builtins.__import__ = guarded
from test_native_entry import NativeEntryTests
suite = unittest.defaultTestLoader.loadTestsFromTestCase(NativeEntryTests)
sys.exit(not unittest.TextTestRunner().run(suite).wasSuccessful())
"""
        env = dict(os.environ, PYTHONPATH=os.pathsep.join((
            os.path.abspath('src/python'), os.path.abspath('tests'))))
        for blocked in ('ctypes', '_ctypes'):
            subprocess.check_call([sys.executable, '-B', '-c', script, blocked], env=env)


class TransactionRecoveryTests(unittest.TestCase):
    """Publication recovery. Schema 2 artifacts (chunks, index, keys, journal, marker) use the same publish path as
    Schema 1 documents. Schema 1 read recovery is tested on a seeded legacy file; publication-failure tests target the
    Schema 2 chunk that holds the battle."""

    def setUp(self):
        root = tempfile.mkdtemp(prefix='dss-recovery-')
        self.addCleanup(shutil.rmtree, root)
        self.history = storage.History(root, 'NA', 7)
        self.path = self.history.path
        self.previous = self.path + '.previous'
        original = storage._replace
        storage._replace = storage._replace_windows27
        self.addCleanup(setattr, storage, '_replace', original)

    def _chunk(self):
        month = partitioned.month_of(NOW - 300)
        return os.path.join(os.path.dirname(self.path), 'partitions', month, '0001.json')

    def test_restart_reads_and_recovers_interrupted_publication(self):
        storage._make_dir(os.path.dirname(self.path))
        storage.write_json(self.path, {'schema_version': 1, 'battles': [record()]})
        os.rename(self.path, self.previous)
        self.assertEqual(self.history.load(), [record()])        # Schema 1 read falls back to .previous
        self.assertFalse(os.path.exists(self.path))
        self.assertEqual(self.history.upsert(record()), 'duplicate')  # migrates first, then recognises the battle
        self.assertEqual(self.history.state(), 'active')
        self.assertEqual(self.history.upsert(record(2)), 'inserted')
        self.assertEqual(len(self.history.load()), 2)
        self.assertEqual(storage.decode(storage._read_bytes(self.previous))['battles'], [record()])

    def test_publish_failure_restores_original(self):
        self.history.upsert(record())
        before = storage._read_bytes(self._chunk())
        original = os.rename

        def reject_publish(source, target):
            if target == self._chunk() and source.endswith('.tmp'):
                raise OSError('synthetic publication failure')
            original(source, target)

        os.rename = reject_publish
        try:
            with self.assertRaises(OSError):
                self.history.upsert(record(2))
        finally:
            os.rename = original
        self.assertEqual(storage._read_bytes(self._chunk()), before)
        # The batch was journaled before the failed publication; recovery replays it exactly once.
        self.assertEqual(self.history.upsert(record(2)), 'duplicate')
        self.assertEqual(len(self.history.load()), 2)

    def test_failed_rollback_preserves_readable_previous(self):
        self.history.upsert(record())
        original = os.rename

        def reject_target(source, target):
            if target == self._chunk():
                raise OSError('synthetic publish and rollback failure')
            original(source, target)

        os.rename = reject_target
        try:
            with self.assertRaises(OSError):
                self.history.upsert(record(2))
        finally:
            os.rename = original
        self.assertFalse(os.path.exists(self._chunk()))
        self.assertEqual(self.history.load(), [record()])          # the readable .previous copy is used
        self.assertEqual(self.history.upsert(record()), 'duplicate')
        self.assertEqual(len(self.history.load()), 2)              # journal replay restored the interrupted batch

    def test_corrupt_primary_is_preserved_even_with_previous(self):
        self.history.upsert(record())
        self.history.upsert(record(2))
        with open(self._chunk(), 'wb') as stream:
            stream.write(b'broken')
        with self.assertRaises(storage.CorruptData):
            self.history.upsert(record(3))
        self.assertEqual(storage._read_bytes(self._chunk()), b'broken')
        self.assertIsNotNone(storage._read_bytes(self._chunk() + '.previous'))
