"""Resumable, bounded migration from Schema 1 battles.json to Schema 2 partitions (Python 2.7 and 3).

States, advanced one bounded unit per step() call:
  open         Takes the migration lock, validates the Schema 1 source with the migration-compatible validator and
               records its SHA-256. A source above LEGACY_AUTOMATIC_LIMIT is not parsed automatically: state
               'maintenance' (see below).
  reset        Refuses a store that holds derived data without a staging marker. Discards staged data, writes the
               staging marker, creates an empty valid index and empty key shards.
  staging      Writes the source rows in batches of CHUNK_SIZE through the journal.
  validating   Reads one staged chunk per step and compares every row with its source record. Checks counts, UTC
               month assignment and the derived index and keys.
  activating   Re-hashes the source, writes the activation marker (the only activation point), removes the staging
               marker.
  done / failed / maintenance

The Schema 1 file is opened for reading only. A failed, interrupted or maintenance-pending migration leaves no
activation marker, so readers keep using Schema 1. A restart begins again at reset.

LEGACY_AUTOMATIC_LIMIT bounds the one synchronous JSON parse of the source in state 'open'. Python 2.7 has no
incremental JSON parser, so a larger source cannot be parsed in bounded units. Such a history is never migrated in
part. It stays readable as Schema 1 and is migrated only by an explicit maintenance call with allow_large=True.
"""
import hashlib

from . import models, partitioned, storage

LEGACY_AUTOMATIC_LIMIT = 4 * 1024 * 1024    # bytes of Schema 1 JSON parsed in one unit automatically
STATES = ('open', 'reset', 'staging', 'validating', 'activating', 'done', 'failed', 'maintenance')


class MigrationFailed(storage.CorruptData):
    """The source or the staged data failed validation. Nothing was activated; the source was not changed."""
    pass


class MaintenanceRequired(Exception):
    """The source is larger than the automatic limit. Not an error: the history stays Schema 1 until maintenance."""
    pass


def read_source(path, limit=LEGACY_AUTOMATIC_LIMIT):
    """(sha256 hex or None, validated rows) for a Schema 1 battles.json.

    Any defect raises storage.CorruptData. A source above limit raises MaintenanceRequired without parsing it. The
    migration-compatible validator keeps structurally valid unknown fields and rejects malformed ones."""
    raw = storage._read_bytes(path)
    if raw is None:
        raw = storage._read_bytes(path + '.previous')
    if raw is None:
        return None, []
    if limit is not None and len(raw) > limit:
        raise MaintenanceRequired('Schema 1 history is %d bytes, above the automatic limit of %d'
                                  % (len(raw), limit))
    try:
        document = storage.decode(raw)
        if (not isinstance(document, dict) or
                models.integer(document.get('schema_version'), 'schema_version') != 1 or
                not isinstance(document.get('battles'), list)):
            raise ValueError('unsupported history schema')
        rows, seen = [], set()
        for data in document['battles']:
            row = models.battle_legacy(data)
            if row['arena_id'] in seen:
                raise ValueError('duplicate arena in history')
            seen.add(row['arena_id'])
            rows.append(row)
    except (ValueError, TypeError, KeyError, OverflowError) as error:
        raise storage.CorruptData('%s: %s' % (path, error))
    return hashlib.sha256(raw).hexdigest(), rows


def source_sha(path):
    raw = storage._read_bytes(path)
    if raw is None:
        raw = storage._read_bytes(path + '.previous')
    if raw is None:
        return None
    return hashlib.sha256(raw).hexdigest()


class Migration(object):
    def __init__(self, source_path, store, realm, account_id, wait=False, limit=LEGACY_AUTOMATIC_LIMIT):
        self.source_path = source_path
        self.store = store
        self.realm = realm
        self.account_id = account_id
        self.wait = wait
        self.limit = limit
        self.state = 'open'
        self.error = None
        self._lock = None
        self._source_sha = None
        self._rows = None
        self._by_arena = None
        self._position = 0
        self._files = None
        self._file_index = 0
        self._seen = None

    @property
    def finished(self):
        return self.state in ('done', 'failed', 'maintenance')

    def step(self):
        """Performs one bounded unit. Returns the state after the unit, or 'busy' when a lock was not acquired."""
        if self.finished:
            return self.state
        try:
            getattr(self, '_' + self.state)()
        except partitioned.LockBusy:
            return 'busy'
        except MaintenanceRequired as error:
            self.error = str(error)
            self.state = 'maintenance'
            self.close()
        except Exception as error:               # any failure stops the migration; nothing is activated
            self._fail('%s: %s' % (type(error).__name__, error))
        return self.state

    def close(self):
        """Releases the migration lock without changing the state. Safe to call more than once."""
        if self._lock is not None:
            partitioned.unlock(self._lock)
            self._lock = None

    def _fail(self, reason):
        self.error = reason
        self.state = 'failed'
        self.close()

    # ---- states --------------------------------------------------------------------------------------
    def _open(self):
        # The migration lock serialises activation for this account. The check below runs under the lock, so a
        # second migration that waited for the lock sees the activation made by the first one and does nothing.
        self._lock = partitioned.try_lock(self.store.migration_lock_path, wait=self.wait)
        if self.store.is_active():
            self.close()
            self.state = 'done'
            return
        self._source_sha, self._rows = read_source(self.source_path, self.limit)
        self._by_arena = dict((row['arena_id'], row) for row in self._rows)
        self.state = 'reset'

    def _reset(self):
        lock = partitioned.try_lock(self.store.lock_path)
        try:
            if self.store.has_derived() and not self.store.is_staging():
                raise partitioned.StoreCorrupt('derived data without a staging marker; not reset')
            self.store.discard_derived_locked()
            self.store.begin_staging_locked()
            self.store.initialize_empty_locked()
        finally:
            partitioned.unlock(lock)
        self._position = 0
        self.state = 'staging'

    def _staging(self):
        batch = self._rows[self._position:self._position + partitioned.CHUNK_SIZE]
        lock = partitioned.try_lock(self.store.lock_path)
        try:
            # A lost or corrupt staging marker stops the migration on every staging unit; it never continues.
            if not self.store.is_staging():
                raise MigrationFailed('staging marker lost during migration')
            if batch:
                self.store._recover_locked()
                self.store.stage_locked(batch)
        finally:
            partitioned.unlock(lock)
        if batch:
            self._position += len(batch)
            return
        self._files = None
        self._seen = set()
        self._file_index = 0
        self.state = 'validating'

    def _validating(self):
        if not self.store.is_staging():
            raise MigrationFailed('staging marker lost during validation')
        if self._files is None:
            self._files = self.store._chunk_files()
        if self._file_index < len(self._files):
            month, number = self._files[self._file_index]
            self._file_index += 1
            for row in self.store._read_chunk(month, number):
                arena = row.get('arena_id')
                source = self._by_arena.get(arena)
                if source is None:
                    raise MigrationFailed('staged row without source record')
                if arena in self._seen:
                    raise MigrationFailed('duplicate staged row')
                if row != source:
                    raise MigrationFailed('record-level mismatch for a staged row')
                if partitioned.month_of(row['battle_started_at']) != month:
                    raise MigrationFailed('row in the wrong UTC month partition')
                self._seen.add(arena)
            return
        if len(self._seen) != len(self._rows):
            raise MigrationFailed('record count mismatch: %d staged, %d source' % (len(self._seen), len(self._rows)))
        if not self.store.derived_valid():
            raise MigrationFailed('derived index or key shards do not match the staged chunks')
        self.state = 'activating'

    def _activating(self):
        lock = partitioned.try_lock(self.store.lock_path)
        try:
            if not self.store.is_staging():
                raise MigrationFailed('staging marker lost before activation')
            if self._source_sha != source_sha(self.source_path):
                raise MigrationFailed('source history changed during migration')
            self.store.activate_locked({'source_sha256': self._source_sha,
                                        'source_records': len(self._rows),
                                        'chunk_size': partitioned.CHUNK_SIZE})
        finally:
            partitioned.unlock(lock)
        self.close()
        self.state = 'done'


def run_to_completion(source_path, store, realm, account_id, allow_large=False, limit=100000):
    """Maintenance API only (synchronous writes and explicit tools). Production uses bounded steps via History.work().

    allow_large=True parses a source above the automatic limit in one explicit call. Waits for the migration lock, so
    concurrent callers serialise; the later caller finds the account active."""
    migration = Migration(source_path, store, realm, account_id, wait=True,
                          limit=None if allow_large else LEGACY_AUTOMATIC_LIMIT)
    for _ in range(limit):
        if migration.step() in ('done', 'failed', 'maintenance'):
            break
    migration.close()
    if migration.state != 'done':
        raise MigrationFailed(migration.error or 'migration did not finish')
    return migration
