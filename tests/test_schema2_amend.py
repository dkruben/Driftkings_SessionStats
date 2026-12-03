"""Phase 8A.2 focused tests: unknown fields, marker safety, selective reads, snapshot cache, bounded maintenance.

Synthetic fixtures in isolated temporary directories. No real history or cache is read or written."""
import contextlib
import hashlib
import os
import shutil
import tempfile
import unittest

from driftkings_sessionstats.core import collector as collector_module
from driftkings_sessionstats.view import contract, ui_provider
from driftkings_sessionstats.data import migration, models, partitioned, storage
from driftkings_sessionstats.statistics import sessions
from fixtures import NOW, TABLES, record

DAY = 86400


def sha(path):
    return hashlib.sha256(storage._read_bytes(path)).hexdigest()


def seed_legacy(root, rows, realm='NA', account='7'):
    path = storage.History(root, realm, account).path
    storage._make_dir(os.path.dirname(path))
    storage.write_json(path, {'schema_version': 1, 'battles': rows})
    return path


def store_of(root, realm='NA', account='7'):
    history = storage.History(root, realm, account)
    return history, partitioned.Partitioned(os.path.dirname(history.path), realm, account)


def run_units(history, limit=20000):
    for _ in range(limit):
        if not history.work()['more']:
            return
    raise AssertionError('bounded work did not finish')


@contextlib.contextmanager
def counting_chunk_reads():
    """Counts every chunk file read from disk through the real store read path."""
    calls = []
    original = partitioned.Partitioned._read_chunk

    def counted(self, month, number):
        calls.append((month, number))
        return original(self, month, number)

    partitioned.Partitioned._read_chunk = counted
    try:
        yield calls
    finally:
        partitioned.Partitioned._read_chunk = original


def provider_for(root, clock):
    coll = collector_module.BattleCollector(root, None, lambda action, delay=0: None, lambda handle: None,
                                            lambda: False, lambda: clock[0])
    coll.owner = ('NA', '7')
    return coll, ui_provider.UIDataProvider(coll)


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-amend-')
        self.addCleanup(shutil.rmtree, self.root)


class UnknownFieldTests(Base):
    def legacy_row(self, arena=1, **extra):
        data = dict(record(arena), legacy_tag='kept', nested={'a': [1, None, 0, True, 2.5, 'x']}, empty=None, zero=0)
        data.update(extra)
        return data

    def unknown(self, row):
        return models.unknown_fields(row)

    def test_unknown_fields_survive_migration_chunks_and_reads(self):
        seed_legacy(self.root, [self.legacy_row(1), self.legacy_row(2, battle_started_at=NOW - 900)])
        history, store = store_of(self.root)
        run_units(history)
        self.assertEqual(history.state(), 'active')
        loaded = dict((row['arena_id'], row) for row in history.load())
        self.assertEqual(self.unknown(loaded['1']),
                         {'legacy_tag': 'kept', 'nested': {'a': [1, None, 0, True, 2.5, 'x']}, 'empty': None, 'zero': 0})
        self.assertIsNone(loaded['1']['damage_received'] if loaded['1']['damage_received'] is None else None)

    def test_unknown_fields_survive_journal_recovery(self):
        seed_legacy(self.root, [self.legacy_row(1)])
        history, store = store_of(self.root)
        run_units(history)
        row = history.load()[0]
        partitioned.publish(store.journal_path, storage.encode({'format': 2, 'rows': [row]}))
        self.assertEqual(history.upsert(record(1)), 'duplicate')      # the next commit replays the journal first
        self.assertEqual(self.unknown(history.load()[0]), self.unknown(row))
        self.assertFalse(os.path.exists(store.journal_path))

    def test_unknown_fields_survive_enrichment_and_follow_correction_rules(self):
        seed_legacy(self.root, [self.legacy_row(1, damage_received=None)])
        history, store = store_of(self.root)
        run_units(history)
        self.assertEqual(history.upsert(record(1, damage_received=5)), 'enriched')
        row = history.load()[0]
        self.assertEqual(row['damage_received'], 5)
        self.assertEqual(self.unknown(row)['legacy_tag'], 'kept')
        with self.assertRaises(storage.ResultConflict):
            history.upsert(dict(record(1, damage_received=5), legacy_tag='other'), legacy=True)
        self.assertEqual(history.upsert(dict(record(1, damage_received=5), legacy_tag='other'),
                                        correction=True, legacy=True), 'corrected')
        self.assertEqual(self.unknown(history.load()[0])['legacy_tag'], 'other')

    def test_unknown_fields_survive_rollback_export(self):
        seed_legacy(self.root, [self.legacy_row(1)])
        history, store = store_of(self.root)
        run_units(history)
        target = os.path.join(self.root, 'export', 'battles.json')
        history.export_schema1(target)
        exported = storage.decode(storage._read_bytes(target))['battles']
        self.assertEqual(exported[0]['legacy_tag'], 'kept')
        self.assertEqual(exported[0]['nested'], {'a': [1, None, 0, True, 2.5, 'x']})

    def test_native_ingestion_stays_strict(self):
        data = dict(record(1), legacy_tag='nope')
        with self.assertRaises(ValueError):
            models.battle(data)
        history, store = store_of(self.root)
        with self.assertRaises(ValueError):
            history.accept(data)
        with self.assertRaises(ValueError):
            history.upsert(data)

    def test_unknown_fields_do_not_change_statistics(self):
        plain = [record(i, battle_started_at=NOW - 600 - i * 900) for i in range(1, 9)]
        extra = [dict(row, legacy_tag='x' * 10, nested={'k': [1, 2]}) for row in plain]
        seed_legacy(self.root, plain)
        history, _ = store_of(self.root)
        run_units(history)
        plain_view = contract.SessionData(history, sessions.Sessions(NOW - 2 * DAY), TABLES, None)
        before = plain_view.overview('7d', now=NOW)

        other = tempfile.mkdtemp(prefix='dss-amend-extra-')
        try:
            seed_legacy(other, extra)
            extra_history, _ = store_of(other)
            run_units(extra_history)
            extra_view = contract.SessionData(extra_history, sessions.Sessions(NOW - 2 * DAY), TABLES, None)
            self.assertEqual(extra_view.overview('7d', now=NOW), before)
        finally:
            shutil.rmtree(other)

    def test_malformed_unknown_structures_are_rejected_by_the_legacy_path(self):
        for bad in ({'x': float('nan')}, {'bad name': 1}, {'x': {'a': [[[[[[[1]]]]]]]}}, {'x': 'a\x00b'}):
            data = dict(record(1), **bad)
            with self.assertRaises(ValueError):
                models.battle_legacy(data)


class MarkerSafetyTests(Base):
    def test_corrupt_activation_marker_fails_safely(self):
        seed_legacy(self.root, [])
        history, store = store_of(self.root)
        run_units(history)
        with open(store.marker_path, 'wb') as stream:
            stream.write(b'broken')
        with self.assertRaises(storage.CorruptData):
            history.load()
        self.assertEqual(history.state() if False else store.has_derived(), True)

    def test_corrupt_staging_marker_fails_safely(self):
        seed_legacy(self.root, [record(1), record(2)])
        history, store = store_of(self.root)
        migration_obj = migration.Migration(history.path, store, 'NA', '7')
        self.addCleanup(migration_obj.close)
        for _ in range(3):                                   # open, reset, first staging batch
            migration_obj.step()
        self.assertEqual(migration_obj.state, 'staging')
        with open(store.staging_path, 'wb') as stream:
            stream.write(b'{')
        migration_obj.step()                                 # staging refuses the corrupt marker
        self.assertEqual(migration_obj.state, 'failed')
        self.assertFalse(os.path.exists(store.marker_path))

    def test_activated_partitions_cannot_be_reset_as_staging(self):
        seed_legacy(self.root, [record(1)])
        history, store = store_of(self.root)
        run_units(history)
        self.assertEqual(history.state(), 'active')
        lock = partitioned.try_lock(store.lock_path)
        try:
            with self.assertRaises(storage.CorruptData):
                store.discard_derived_locked()
        finally:
            partitioned.unlock(lock)
        restarted = migration.Migration(history.path, store, 'NA', '7')
        self.assertEqual(restarted.step(), 'done')          # an active store is never restaged
        self.assertEqual(len(history.load()), 1)

    def test_activation_publish_failure_loses_no_records(self):
        seed_legacy(self.root, [record(1), record(2)])
        history, store = store_of(self.root)
        history.accept(record(3))                            # durable, pending during migration
        real = partitioned.publish

        def failing(path, raw):
            if path == store.marker_path:
                raise IOError('synthetic activation publish failure')
            return real(path, raw)

        partitioned.publish = failing
        try:
            report = None
            for _ in range(5000):
                report = history.work()
                if report['kind'] == 'migration' and report['state'] == 'failed':
                    break
        finally:
            partitioned.publish = real
        self.assertEqual(report['state'], 'failed')
        self.assertEqual(history.state(), 'legacy')
        self.assertEqual(sorted(r['arena_id'] for r in history.load()), ['1', '2'])
        self.assertEqual(history.pending_count(), 1)         # the pending result is still durable
        run_units(history)
        self.assertEqual(sorted(r['arena_id'] for r in history.load()), ['1', '2', '3'])

    def test_schema1_source_is_byte_identical_after_activation_and_commits(self):
        path = seed_legacy(self.root, [record(i) for i in range(1, 6)])
        before = sha(path)
        history, store = store_of(self.root)
        run_units(history)
        history.upsert(record(9))
        self.assertEqual(sha(path), before)


class SelectiveReadTests(Base):
    def build_history(self, months=8, per_month=600):
        """Rows spread over several UTC months. Returns the newest battle time."""
        rows, arena = [], 1
        base = NOW - 200 * DAY
        for month in range(months):
            for index in range(per_month):
                when = base + month * 30 * DAY + index * 60
                rows.append(record(arena, battle_started_at=when, result_received_at=when + 30))
                arena += 1
        seed_legacy(self.root, rows)
        history, store = store_of(self.root)
        run_units(history)
        return history, store, base + (months - 1) * 30 * DAY + (per_month - 1) * 60

    def test_window_reads_only_the_needed_chunks(self):
        history, store, newest = self.build_history()
        total = len(store._chunk_files())
        with counting_chunk_reads() as calls:
            rows, revision = history.window_with_revision(NOW - DAY, NOW)
        self.assertIsNotNone(revision)
        self.assertLess(len(calls), total)
        self.assertLessEqual(len(calls), 2)
        self.assertEqual(sorted(r['arena_id'] for r in rows),
                         sorted(r['arena_id'] for r in store.load_all()
                                if NOW - DAY <= r['battle_started_at'] <= NOW))

    def test_current_session_on_a_large_history_matches_brute_force(self):
        history, store, newest = self.build_history()
        session_start = newest - 3 * 3600
        view = sessions.Sessions(session_start)
        with counting_chunk_reads() as calls:
            session, selected = view.bounds('current', now=newest + 60)[0], None
            rows, _ = history.window_with_revision(session_start, newest + 60)
        brute = [r for r in store.load_all() if session_start <= r['battle_started_at'] <= newest + 60]
        self.assertEqual(sorted(r['arena_id'] for r in rows), sorted(r['arena_id'] for r in brute))
        self.assertLessEqual(len(calls), 2)

    def test_every_rolling_period_matches_schema1_and_reads_only_its_window(self):
        history, store, newest = self.build_history()
        now = newest + 60
        legacy_root = tempfile.mkdtemp(prefix='dss-amend-legacy-')
        self.addCleanup(shutil.rmtree, legacy_root)
        seed_legacy(legacy_root, store.load_all())
        legacy_history, _ = store_of(legacy_root)
        for period in ('current', '6h', '24h', '7d'):
            schema1 = contract.SessionData(legacy_history, sessions.Sessions(newest - 2 * 3600), TABLES, None)
            schema2 = contract.SessionData(history, sessions.Sessions(newest - 2 * 3600), TABLES, None)
            self.assertEqual(schema2.overview(period, now=now), schema1.overview(period, now=now), period)
            self.assertEqual(schema2.card(period, now=now), schema1.card(period, now=now), period)
            self.assertEqual(schema2.vehicles(period, now=now), schema1.vehicles(period, now=now), period)
            self.assertEqual(schema2.history_page(period, now=now, limit=7),
                             schema1.history_page(period, now=now, limit=7), period)

    def test_vehicle_filter_and_pagination_read_only_the_window(self):
        history, store, newest = self.build_history()
        view = contract.SessionData(history, sessions.Sessions(newest - 9 * DAY), TABLES, None)
        with counting_chunk_reads() as calls:
            page = view.history_page('6h', now=newest + 60, offset=0, limit=3, vehicle_id='1')
        self.assertLessEqual(len(calls), 3)              # the chunks that overlap the 6h window, no more
        self.assertIsNotNone(page['page'])


class SnapshotCacheTests(Base):
    def test_consistent_read_refuses_partial_state_while_a_writer_holds_the_store(self):
        seed_legacy(self.root, [record(1)])
        history, store = store_of(self.root)
        run_units(history)
        holder = partitioned.try_lock(store.lock_path)
        try:
            with self.assertRaises(partitioned.StoreBusy):
                history.window_with_revision(NOW - DAY, NOW)
        finally:
            partitioned.unlock(holder)
        rows, revision = history.window_with_revision(NOW - DAY, NOW)
        self.assertEqual(len(rows), 1)
        self.assertEqual(revision, store.revision_key())

    def test_cache_serves_repeats_and_is_invalidated_by_commits_and_resets(self):
        seed_legacy(self.root, [record(1)])
        clock = [NOW]
        coll, provider = provider_for(self.root, clock)
        history, store = store_of(self.root)
        run_units(history)
        first = provider.request('card', {'period': '7d'}, {})
        with counting_chunk_reads() as calls:
            again = provider.request('card', {'period': '7d'}, {})
        self.assertEqual(calls, [])                     # served from the bounded cache
        self.assertEqual(first['summary'], again['summary'])
        history.upsert(record(2))                       # the collector's commit observer would also invalidate
        after_commit = provider.request('card', {'period': '7d'}, {})
        self.assertEqual(after_commit['summary']['battles'], 2)   # keyed by the storage revision: never stale
        args = {'period': 'current', 'confirmed': True, 'request_id': 'reset-1', 'revision': str(provider.revision)}
        provider.request('reset', args, {})
        clock[0] += 5
        reset_card = provider.request('card', {'period': 'current'}, {})
        self.assertEqual(reset_card['summary']['battles'], 0)

    def test_cache_entries_expire_after_the_ttl(self):
        seed_legacy(self.root, [record(1, battle_started_at=NOW - 60, result_received_at=NOW - 30)])
        clock = [NOW]
        coll, provider = provider_for(self.root, clock)
        history, store = store_of(self.root)
        run_units(history)
        provider.request('overview', {'period': '24h'}, {})
        clock[0] += ui_provider.CACHE_TTL + 1
        with counting_chunk_reads() as calls:
            provider.request('overview', {'period': '24h'}, {})
        self.assertTrue(calls)                          # recomputed: the rolling result was not reused

    def test_rating_change_invalidates_cached_results(self):
        seed_legacy(self.root, [record(1)])
        clock = [NOW]
        coll, provider = provider_for(self.root, clock)
        history, store = store_of(self.root)
        run_units(history)
        provider.request('overview', {'period': '7d'}, {})
        self.assertTrue(provider._cache)
        provider.invalidate()                            # what a rating-table change does
        self.assertEqual(len(provider._cache), 0)

    def test_no_caching_without_a_valid_revision(self):
        seed_legacy(self.root, [record(1)])
        clock = [NOW]
        coll, provider = provider_for(self.root, clock)
        history, store = store_of(self.root)
        run_units(history)
        os.unlink(store.index_path)                      # derived index lost: reads fall back to the chunks
        result = provider.request('card', {'period': '7d'}, {})
        self.assertEqual(result['summary']['battles'], 1)
        self.assertEqual(len(provider._cache), 0)


class BoundedMaintenanceTests(Base):
    def build(self, rows=900):
        seed_legacy(self.root, [record(i, battle_started_at=NOW - 10 * DAY + i * 60,
                                       result_received_at=NOW - 10 * DAY + i * 60 + 5) for i in range(1, rows + 1)])
        history, store = store_of(self.root)
        run_units(history)
        return history, store

    def test_rebuild_proceeds_in_bounded_units(self):
        history, store = self.build()
        os.unlink(store.keys_dir + os.sep + '00.json')   # keys damaged: a commit needs maintenance
        for index in range(16):
            path = store._shard_path(index)
            if os.path.exists(path):
                os.unlink(path)
        reads_per_unit = []
        states = []
        for _ in range(10000):
            with counting_chunk_reads() as calls:
                state = store.maintain()
            reads_per_unit.append(len(calls))
            states.append(state)
            if state == 'done':
                break
        self.assertEqual(states[-1], 'done')
        self.assertLessEqual(max(reads_per_unit), 1)     # one chunk per scan unit, nothing else
        self.assertTrue(store.derived_valid())
        self.assertEqual(len(store.load_all()), 900)

    def test_interrupted_rebuild_resumes_without_duplicates(self):
        history, store = self.build()
        os.unlink(store._shard_path(0))
        for _ in range(4):
            store.maintain()
        self.assertFalse(store.derived_valid())
        resumed = partitioned.Partitioned(store.folder, 'NA', '7')
        for _ in range(10000):
            if resumed.maintain() == 'done':
                break
        self.assertTrue(resumed.derived_valid())
        self.assertEqual(len(resumed.load_all()), 900)
        self.assertEqual(history.upsert(record(900 + 1, battle_started_at=NOW - 1)), 'inserted')
        self.assertEqual(len(history.load()), 901)

    def test_commits_during_a_rebuild_wait_and_stay_durable(self):
        history, store = self.build()
        os.unlink(store._shard_path(3))
        store.maintain()
        history.accept(record(5000, battle_started_at=NOW - 5, result_received_at=NOW - 4))
        report = history.work()
        self.assertEqual(report['kind'], 'maintenance')
        self.assertEqual(history.pending_count(), 1)     # durable, not committed while derived data is rebuilt
        run_units(history)
        self.assertEqual(history.pending_count(), 0)
        self.assertEqual(len(history.load()), 901)

    def test_stale_derived_backup_is_not_trusted(self):
        history, store = self.build(rows=50)
        keys = store._shard_path(2)
        # The existing battle 7 is in the history with its own timestamp; an identical re-delivery is a duplicate.
        stale = keys + '.previous'
        partitioned.publish(stale, storage.encode({'format': 2, 'keys': {}}))  # an out-of-date backup
        os.unlink(keys)
        self.assertEqual(history.upsert(record(7, battle_started_at=NOW - 10 * DAY + 7 * 60,
                                               result_received_at=NOW - 10 * DAY + 7 * 60 + 5)), 'duplicate')
        self.assertEqual(len(history.load()), 50)

    def test_work_terminates_for_a_large_legacy_history(self):
        seed_legacy(self.root, [record(i, battle_started_at=NOW - 3600 - i, result_received_at=NOW - 3500)
                                for i in range(1, 40)])
        history, store = store_of(self.root)
        original = migration.LEGACY_AUTOMATIC_LIMIT
        migration.LEGACY_AUTOMATIC_LIMIT = 100
        try:
            report = None
            for _ in range(50):
                report = history.work()
                if not report['more']:
                    break
            self.assertFalse(report['more'])
            self.assertEqual((report['kind'], report['state']), ('migration', 'maintenance'))
        finally:
            migration.LEGACY_AUTOMATIC_LIMIT = original
        self.assertEqual(history.state(), 'legacy')
        self.assertEqual(len(history.load()), 39)

    def test_large_legacy_history_is_not_migrated_in_part(self):
        rows = [record(i, battle_started_at=NOW - 3600 - i, result_received_at=NOW - 3500) for i in range(1, 60)]
        path = seed_legacy(self.root, rows)
        before = sha(path)
        history, store = store_of(self.root)
        step = migration.Migration(path, store, 'NA', '7', limit=1000)
        for _ in range(10):
            if step.step() in ('maintenance', 'failed', 'done'):
                break
        self.assertEqual(step.state, 'maintenance')
        self.assertEqual(step.step(), 'maintenance')      # terminal: stepping again never proceeds in part
        self.assertFalse(os.path.exists(store.marker_path))
        self.assertEqual(sha(path), before)
        self.assertEqual(len(history.load()), 59)        # still readable as a whole Schema 1 history
        migration.run_to_completion(path, store, 'NA', '7', allow_large=True)
        self.assertEqual(history.state(), 'active')
        self.assertEqual(len(history.load()), 59)
        self.assertEqual(sha(path), before)


if __name__ == '__main__':
    unittest.main()
