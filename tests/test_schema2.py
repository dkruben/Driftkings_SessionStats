"""Schema 2 storage: migration, activation, pending durability, recovery, rollback and statistical equivalence.

Synthetic fixtures in isolated temporary directories only. No real EU or NA history is read or written."""
import calendar
import hashlib
import os
import shutil
import tempfile
import unittest

from driftkings_sessionstats.view import contract
from driftkings_sessionstats.data import migration, partitioned, storage
from driftkings_sessionstats.statistics import sessions
from fixtures import NOW, TABLES, record


def partitioned_unknown(row):
    from driftkings_sessionstats.data import models
    return models.unknown_fields(row)


def battles_path(root, realm, account):
    return storage.History(root, realm, account).path


def seed_legacy(root, realm, account, rows):
    path = battles_path(root, realm, account)
    storage._make_dir(os.path.dirname(path))
    storage.write_json(path, {'schema_version': 1, 'battles': rows})
    return path


def sha(path):
    return hashlib.sha256(storage._read_bytes(path)).hexdigest()


def utc(year, month, day, hour=0, minute=0, second=0):
    return calendar.timegm((year, month, day, hour, minute, second, 0, 0, 0))


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-schema2-')
        self.addCleanup(shutil.rmtree, self.root)

    def store_for(self, realm, account):
        history = storage.History(self.root, realm, account)
        return history, partitioned.Partitioned(os.path.dirname(history.path), history.realm, history.account_id)

    def run_units(self, history, limit=5000):
        for _ in range(limit):
            report = history.work()
            if not report['more']:
                return report
        self.fail('bounded work did not finish')


class MigrationTests(Base):
    def test_empty_history_activates_without_a_source(self):
        history, store = self.store_for('NA', '7')
        self.assertEqual(history.state(), 'empty')
        self.assertEqual(history.load(), [])
        self.run_units(history)  # no pending results: nothing to do, nothing created
        self.assertEqual(history.state(), 'empty')
        self.assertEqual(history.upsert(record()), 'inserted')
        self.assertEqual(history.state(), 'active')
        self.assertEqual(storage.decode(storage._read_bytes(store.marker_path))['source_records'], 0)

    def test_existing_schema1_migrates_and_source_is_preserved_byte_for_byte(self):
        rows = [record(i, battle_started_at=NOW - 3600 * i) for i in range(1, 6)]
        path = seed_legacy(self.root, 'NA', '7', rows)
        before = sha(path)
        history, store = self.store_for('NA', '7')
        self.assertEqual(history.state(), 'legacy')
        self.assertEqual(sorted(history.load(), key=lambda r: r['arena_id']), sorted(rows, key=lambda r: r['arena_id']))
        self.run_units(history)
        self.assertEqual(history.state(), 'active')
        self.assertEqual(sha(path), before)
        self.assertEqual(sorted(history.load(), key=lambda r: r['arena_id']), sorted(rows, key=lambda r: r['arena_id']))
        marker = storage.decode(storage._read_bytes(store.marker_path))
        self.assertEqual((marker['source_records'], marker['source_sha256']), (5, before))

    def test_multiple_months_utc_boundary_and_chunks(self):
        def at(arena, when):
            return record(arena, battle_started_at=when, result_received_at=when + 60)
        boundary = [at(1, utc(2026, 1, 31, 23, 59, 59)), at(2, utc(2026, 2, 1, 0, 0, 0))]
        bulk = [at(10 + i, utc(2026, 3, 1) + i) for i in range(600)]
        seed_legacy(self.root, 'NA', '7', boundary + bulk)
        history, store = self.store_for('NA', '7')
        self.run_units(history)
        months = store._chunk_files()
        self.assertEqual(sorted(set(m for m, n in months)), ['2026-01', '2026-02', '2026-03'])
        self.assertEqual([n for m, n in months if m == '2026-03'], [1, 2, 3])
        for month, number in months:
            self.assertLessEqual(len(store._read_chunk(month, number)), partitioned.CHUNK_SIZE)
        self.assertEqual(len(history.load()), 602)

    def test_multiple_accounts_and_realms_stay_isolated(self):
        seed_legacy(self.root, 'NA', '7', [record(1)])
        seed_legacy(self.root, 'NA', '8', [record(2, account_id='8')])
        seed_legacy(self.root, 'EU', '7', [record(3, realm='EU')])
        for realm, account in (('NA', '7'), ('NA', '8'), ('EU', '7')):
            self.run_units(storage.History(self.root, realm, account))
        self.assertEqual([r['arena_id'] for r in storage.History(self.root, 'NA', '7').load()], ['1'])
        self.assertEqual([r['arena_id'] for r in storage.History(self.root, 'NA', '8').load()], ['2'])
        self.assertEqual([r['arena_id'] for r in storage.History(self.root, 'EU', '7').load()], ['3'])

    def test_null_and_zero_values_are_preserved(self):
        rows = [record(1, damage_received=None, base_xp=0, deaths=0, net_credits=-5, survived=False)]
        seed_legacy(self.root, 'NA', '7', rows)
        history, _ = self.store_for('NA', '7')
        self.run_units(history)
        self.assertEqual(history.load(), rows)

    def test_unknown_fields_are_preserved_losslessly_during_migration(self):
        # Phase 8A.2: structurally valid unknown legacy fields survive migration unchanged (nested values included).
        legacy = dict(record(1), legacy_tag='kept', nested={'a': [1, None, 0, True, 2.5, 'x']}, empty=None, zero=0)
        seed_legacy(self.root, 'NA', '7', [legacy])
        history, store = self.store_for('NA', '7')
        self.run_units(history)
        self.assertEqual(history.state(), 'active')
        loaded = history.load()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(partitioned_unknown(loaded[0]),
                         {'legacy_tag': 'kept', 'nested': {'a': [1, None, 0, True, 2.5, 'x']}, 'empty': None, 'zero': 0})

    def test_malformed_unknown_fields_fail_safely(self):
        data = dict(record(1), unsafe={'a': [[[[[[[[1]]]]]]]]})        # deeper than the structure limit
        path = seed_legacy(self.root, 'NA', '7', [data])
        before = sha(path)
        history, store = self.store_for('NA', '7')
        self.run_units(history)
        self.assertEqual(history.state(), 'legacy')
        self.assertFalse(os.path.exists(store.marker_path))
        self.assertEqual(sha(path), before)

    def test_conflicting_duplicates_fail_safely(self):
        first, second = record(1), record(1, damage_received=12)
        path = seed_legacy(self.root, 'NA', '7', [first, second])
        before = sha(path)
        history, store = self.store_for('NA', '7')
        self.run_units(history)
        self.assertEqual(history.state(), 'legacy')
        self.assertFalse(os.path.exists(store.marker_path))
        self.assertEqual(sha(path), before)

    def test_corrupt_source_is_never_activated(self):
        path = seed_legacy(self.root, 'NA', '7', [])
        with open(path, 'wb') as stream:
            stream.write(b'{"battles":')
        history, store = self.store_for('NA', '7')
        self.run_units(history)
        self.assertFalse(os.path.exists(store.marker_path))
        with self.assertRaises(storage.CorruptData):
            history.load()


class InterruptionAndConcurrencyTests(Base):
    def test_migration_interruption_and_restart(self):
        rows = [record(i, battle_started_at=NOW - i) for i in range(1, 601)]
        path = seed_legacy(self.root, 'NA', '7', rows)
        before = sha(path)
        history, store = self.store_for('NA', '7')
        first = migration.Migration(path, store, 'NA', '7')
        for _ in range(4):          # open, reset, two staging batches: then the process "stops"
            first.step()
        first.close()
        self.assertFalse(os.path.exists(store.marker_path))
        self.assertEqual(len(history.load()), 600)   # readers still see the complete Schema 1 source
        self.run_units(history)
        self.assertEqual(history.state(), 'active')
        self.assertEqual(len(history.load()), 600)
        self.assertEqual(sha(path), before)

    def test_activation_interruption_keeps_schema1_until_restart(self):
        path = seed_legacy(self.root, 'NA', '7', [record(1)])
        history, store = self.store_for('NA', '7')
        real = partitioned.Partitioned.activate_locked
        calls = []

        def failing(self_store, metadata):
            calls.append(metadata)
            raise IOError('synthetic activation failure')

        partitioned.Partitioned.activate_locked = failing
        try:
            report = history.work()
            while report['more'] and report['kind'] == 'migration':
                report = history.work()
        finally:
            partitioned.Partitioned.activate_locked = real
        self.assertEqual(report['state'], 'failed')
        self.assertEqual(len(calls), 1)
        self.assertFalse(os.path.exists(store.marker_path))
        self.assertEqual(history.state(), 'legacy')
        self.assertEqual(history.load(), [record(1)])
        self.run_units(history)
        self.assertEqual(history.state(), 'active')

    def test_concurrent_migration_is_prevented(self):
        path = seed_legacy(self.root, 'NA', '7', [record(1)])
        _, store = self.store_for('NA', '7')
        holder = partitioned.try_lock(store.migration_lock_path)
        try:
            other = migration.Migration(path, store, 'NA', '7')
            self.assertEqual(other.step(), 'busy')
            self.assertEqual(other.state, 'open')
            self.assertFalse(os.path.exists(store.marker_path))
        finally:
            partitioned.unlock(holder)

    def test_busy_store_lock_is_not_waited_for(self):
        history, store = self.store_for('NA', '7')
        history.upsert(record(1))
        history.accept(record(2))
        holder = partitioned.try_lock(store.lock_path)
        try:
            report = history.work()
            self.assertEqual((report['kind'], report['state'], report['more']), ('commit', 'busy', True))
            self.assertEqual(history.pending_count(), 1)
        finally:
            partitioned.unlock(holder)
        self.run_units(history)
        self.assertEqual(len(history.load()), 2)

    def test_busy_retries_use_bounded_delays(self):
        from driftkings_sessionstats.core.collector import BattleCollector, RETRY_DELAYS, RETRY_LIMIT
        history, store = self.store_for('NA', '7')
        history.upsert(record(1))
        history.accept(record(2))
        queue = []

        def schedule(action, delay=0):
            queue.append((action, delay))
            return action

        collector = BattleCollector(self.root, None, schedule, lambda handle: None, lambda: False, lambda: NOW)
        collector.owner = ('NA', '7')
        collector._store = history
        holder = partitioned.try_lock(store.lock_path)
        try:
            collector._schedule()
            delays = []
            while queue:
                action, delay = queue.pop(0)
                delays.append(delay)
                action()
        finally:
            partitioned.unlock(holder)
        self.assertEqual(delays, [0] + list(RETRY_DELAYS)[:RETRY_LIMIT])
        self.assertEqual(history.pending_count(), 1)
        self.assertEqual(len(history.load()), 1)
        self.assertEqual(queue, [])

    def test_pending_processing_interruption_is_recovered_without_duplicates(self):
        history, store = self.store_for('NA', '7')
        history.upsert(record(1))
        history.accept(record(2))
        real = partitioned.Partitioned.commit_locked

        def failing(self_store, incoming, correction=False):
            raise IOError('synthetic commit failure')

        partitioned.Partitioned.commit_locked = failing
        try:
            report = history.work()
        finally:
            partitioned.Partitioned.commit_locked = real
        self.assertEqual(report['state'], 'retry')
        self.assertEqual(history.pending_count(), 1)
        self.assertEqual(len(history.load()), 1)
        self.run_units(history)
        self.assertEqual(sorted(r['arena_id'] for r in history.load()), ['1', '2'])
        self.assertEqual(history.pending_count(), 0)

    def test_one_pending_record_per_unit(self):
        history, store = self.store_for('NA', '7')
        history.upsert(record(1))
        for arena in (2, 3, 4):
            history.accept(record(arena))
        report = history.work()
        self.assertEqual(report['kind'], 'commit')
        self.assertEqual(len(history.load()), 2)
        self.assertEqual(history.pending_count(), 2)
        self.assertTrue(report['more'])

    def test_late_result_during_migration_is_retained_and_committed_once(self):
        seed_legacy(self.root, 'NA', '7', [record(i) for i in range(1, 6)])
        history, store = self.store_for('NA', '7')
        history.work()                              # open
        history.accept(record(99))                  # a late battle arrives during migration
        self.assertNotIn('99', [r['arena_id'] for r in history.load()])   # queued, not committed
        self.run_units(history)
        arenas = sorted(r['arena_id'] for r in history.load())
        self.assertEqual(arenas.count('99'), 1)
        self.assertEqual(len(arenas), 6)
        self.assertEqual(history.pending_count(), 0)

    def test_late_result_for_an_older_month_lands_in_its_own_partition(self):
        january = utc(2026, 1, 15, 12)
        seed_legacy(self.root, 'NA', '7', [record(1, battle_started_at=january, result_received_at=january + 60),
                                           record(2, battle_started_at=utc(2026, 2, 3), result_received_at=utc(2026, 2, 3) + 60)])
        history, store = self.store_for('NA', '7')
        self.run_units(history)
        late = record(9, battle_started_at=january + 30, result_received_at=utc(2026, 2, 20))
        history.accept(late)
        self.run_units(history)
        months = {}
        for month, number in store._chunk_files():
            for row in store._read_chunk(month, number):
                months[row['arena_id']] = month
        self.assertEqual(months, {'1': '2026-01', '2': '2026-02', '9': '2026-01'})

    def test_stale_temporary_files_are_swept_and_never_read(self):
        history, store = self.store_for('NA', '7')
        history.upsert(record(1))
        stale = os.path.join(store.partitions_dir, partitioned.month_of(NOW - 300), '.dss-stale.tmp')
        with open(stale, 'wb') as stream:
            stream.write(b'half written')
        self.assertEqual(history.upsert(record(2)), 'inserted')
        self.assertFalse(os.path.exists(stale))
        self.assertEqual(len(history.load()), 2)

    def test_duplicate_journal_replay_does_not_insert_twice(self):
        history, store = self.store_for('NA', '7')
        history.upsert(record(1))
        row = record(2)
        history.upsert(row)
        partitioned.publish(store.journal_path, storage.encode({'format': 2, 'rows': [row]}))
        self.assertEqual(history.upsert(row), 'duplicate')
        self.assertEqual(len(history.load()), 2)
        self.assertFalse(os.path.exists(store.journal_path))

    def test_lost_activation_marker_is_refused_not_reset(self):
        history, store = self.store_for('NA', '7')
        history.upsert(record(1))
        history.upsert(record(2))
        os.unlink(store.marker_path)
        with self.assertRaises(storage.CorruptData):
            history.load()
        self.assertEqual(len(store._chunk_files()), 1)      # committed partitions are untouched
        self.assertEqual(len(store.load_all()), 2)

    def test_corrupt_index_is_recovered_from_chunks(self):
        history, store = self.store_for('NA', '7')
        history.upsert(record(1))
        history.upsert(record(2))
        with open(store.index_path, 'wb') as stream:
            stream.write(b'garbage')
        self.assertEqual(len(history.load()), 2)     # chunks are authoritative for reads
        self.assertEqual(history.upsert(record(3)), 'inserted')
        self.assertIsNotNone(store._verified_meta())
        self.assertEqual(len(history.load()), 3)

    def test_missing_key_shard_is_rebuilt_before_commit(self):
        history, store = self.store_for('NA', '7')
        history.upsert(record(1))
        os.unlink(store._shard_path(partitioned._shard('1')))
        self.assertEqual(history.upsert(record(1)), 'duplicate')
        self.assertEqual(len(history.load()), 1)


class PendingAndRollbackTests(Base):
    def test_export_reconciles_committed_and_pending_without_overwriting(self):
        history, store = self.store_for('NA', '7')
        history.upsert(record(1))
        history.accept(record(2))
        target = os.path.join(self.root, 'export', 'battles.json')
        report = history.export_schema1(target)
        self.assertEqual((report['battles'], report['pending_rows']), (2, 1))
        exported = storage.decode(storage._read_bytes(target))
        self.assertEqual(sorted(r['arena_id'] for r in exported['battles']), ['1', '2'])
        with self.assertRaises(OSError):
            history.export_schema1(target)

    def test_export_refuses_conflicting_pending_result(self):
        history, store = self.store_for('NA', '7')
        history.upsert(record(1))
        history.accept(record(1, damage_received=12))
        with self.assertRaises(ValueError):
            history.export_schema1(os.path.join(self.root, 'export.json'))

    def test_invalid_pending_file_is_quarantined_not_dropped(self):
        history, store = self.store_for('NA', '7')
        history.upsert(record(1))
        name = store.spool(record(2))
        with open(os.path.join(store.pending_dir, name), 'wb') as stream:
            stream.write(b'not json')
        report = history.work()
        self.assertEqual(report['state'], 'rejected')
        self.assertTrue(os.path.isfile(os.path.join(store.rejected_dir, name)))
        self.assertEqual(history.pending_count(), 0)

    def test_pending_is_durable_across_a_new_store_instance(self):
        history, store = self.store_for('NA', '7')
        history.upsert(record(1))
        history.accept(record(2))
        restarted, _ = self.store_for('NA', '7')
        self.assertEqual(restarted.pending_count(), 1)
        self.run_units(restarted)
        self.assertEqual(len(restarted.load()), 2)


class EquivalenceTests(Base):
    def payloads(self, history):
        view = contract.SessionData(history, sessions.Sessions(NOW - 400), TABLES, None)
        return {
            'overview_7d': view.overview('7d', now=NOW),
            'overview_current': view.overview('current', now=NOW),
            'card_24h': view.card('24h', now=NOW),
            'vehicles_6h': view.vehicles('6h', now=NOW),
            'history_7d': view.history_page('7d', now=NOW, limit=50),
        }

    def test_statistics_are_identical_before_and_after_migration(self):
        rows = []
        for index in range(1, 41):
            rows.append(record(index, vehicle_id=str(1 + index % 4),
                               battle_started_at=NOW - 500 - index * 3000,
                               result=('victory', 'defeat', 'draw')[index % 3],
                               damage_dealt=900 + index * 17,
                               damage_received=None if index % 7 == 0 else 300 + index,
                               kills=index % 3, base_xp=100 + index, deaths=index % 2,
                               survived=bool(index % 2), assistance_total=index * 2))
        seed_legacy(self.root, 'NA', '7', rows)
        history, store = self.store_for('NA', '7')
        before = self.payloads(history)
        self.run_units(history)
        self.assertEqual(history.state(), 'active')
        self.assertEqual(self.payloads(history), before)


if __name__ == '__main__':
    unittest.main()
