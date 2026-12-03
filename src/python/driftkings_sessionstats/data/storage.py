"""Recoverable JSON storage with one cooperating writer per document."""
from contextlib import contextmanager
import errno
import hashlib
import json
import os
import tempfile

from . import models, records

if os.name == 'nt':
    import msvcrt
else:
    import fcntl


class CorruptData(ValueError):
    """A persisted document failed validation and was preserved."""


ResultConflict = records.ResultConflict


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError('invalid JSON constant: ' + value)


def decode(raw):
    return json.loads(raw.decode('utf-8-sig'), object_pairs_hook=_pairs,
                      parse_constant=_invalid_constant)


def encode(value):
    return json.dumps(value, allow_nan=False, ensure_ascii=True,
                      separators=(',', ':'), sort_keys=True).encode('ascii')


def read_json(path, default, validate):
    raw = _read_bytes(path)
    if raw is None:
        # During Windows Python 2 replacement the old document has this name.
        raw = _read_bytes(path + '.previous')
        if raw is None:
            # Publication or restoration may have completed between the two opens.
            raw = _read_bytes(path)
        if raw is None:
            return default
    try:
        return validate(decode(raw))
    except (ValueError, TypeError, KeyError, OverflowError) as error:
        raise CorruptData('%s: %s' % (path, error))


def _read_bytes(path):
    try:
        with open(path, 'rb') as stream:
            return stream.read()
    except IOError as error:
        if error.errno == errno.ENOENT:
            return None
        raise


def _make_dir(path):
    try:
        os.makedirs(path)
    except OSError as error:
        if error.errno != errno.EEXIST or not os.path.isdir(path):
            raise


@contextmanager
def writer(path, wait=True):
    """Lock across the entire read/modify/write transaction."""
    _make_dir(os.path.dirname(path))
    # Keep the lock file so a second process always locks the same object.
    with open(path + '.lock', 'a+b') as stream:
        stream.seek(0)
        if os.name == 'nt':
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK if wait else msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            previous = path + '.previous'
            if not os.path.lexists(path) and os.path.lexists(previous):
                os.rename(previous, path)
            yield
        finally:
            stream.seek(0)
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _replace(source, target):
    replace = getattr(os, 'replace', None)
    if replace is not None:
        replace(source, target)
    elif os.name != 'nt':
        os.rename(source, target)
    else:
        _replace_windows27(source, target)


def _replace_windows27(source, target):
    """Publish with two renames under the writer lock, retaining the prior file."""
    previous = target + '.previous'
    if not os.path.lexists(target):
        os.rename(source, target)
        return
    if os.path.lexists(previous):
        os.unlink(previous)  # The current document is still in place.
    os.rename(target, previous)
    try:
        os.rename(source, target)
    except Exception:
        # If this also fails, the prior document remains readable at .previous.
        os.rename(previous, target)
        raise


def write_json(path, document):
    """Caller holds the document's writer lock."""
    raw = encode(document)
    with tempfile.NamedTemporaryFile(dir=os.path.dirname(path), prefix='.dss-',
                                     suffix='.tmp', delete=False) as stream:
        temporary = stream.name
        try:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            _replace(temporary, path)
        finally:
            if not stream.closed:
                stream.close()
            if os.path.exists(temporary):
                os.unlink(temporary)


class History(object):
    """The single storage boundary for one realm and account.

    Schema 1 (battles.json) is read until migration activates Schema 2 (partitioned, see partitioned.py). Writes go to
    Schema 2 only. Production code drives the bounded operations (accept, work); upsert and open_writer are
    synchronous maintenance and test APIs that complete a migration first."""

    def __init__(self, root, realm, account_id):
        self.realm = models.realm_id(realm)
        self.account_id = models.identifier(account_id, 'account_id')
        self.path = os.path.join(os.path.abspath(root), 'history', self.realm,
                                 self.account_id, 'battles.json')
        self._migration = None

    def _record(self, data):
        row = models.battle(data)
        if (row['realm'], row['account_id']) != (self.realm, self.account_id):
            raise ValueError('battle belongs to a different history')
        return row

    def _legacy_record(self, data):
        """Schema 1 rows: known fields validated as before, structurally valid unknown fields preserved."""
        row = models.battle_legacy(data)
        if (row['realm'], row['account_id']) != (self.realm, self.account_id):
            raise ValueError('battle belongs to a different history')
        return row

    def _check_owner(self, row):
        if (row.get('realm'), row.get('account_id')) != (self.realm, self.account_id):
            raise ValueError('battle belongs to a different history')

    def _partitioned(self):
        from . import partitioned
        return partitioned.Partitioned(os.path.dirname(self.path), self.realm, self.account_id)

    def state(self):
        """'active' (Schema 2 is authoritative), 'legacy' (Schema 1 file, not yet migrated) or 'empty'."""
        if self._partitioned().is_active():
            return 'active'
        if os.path.lexists(self.path) or os.path.lexists(self.path + '.previous'):
            return 'legacy'
        return 'empty'

    def _activate_for_write(self):
        """Synchronous maintenance path: completes the migration and any derived rebuild first."""
        from . import migration
        store = self._partitioned()
        if not store.is_active():
            migration.run_to_completion(self.path, store, self.realm, self.account_id)
        elif not store.derived_valid():
            store.maintain_to_completion()
        return store

    # ---- bounded production operations -------------------------------------------------------
    def accept(self, data):
        """Durably accepts one normalized result before any commit. Returns the pending name."""
        return self._partitioned().spool(self._record(data))

    def pending_count(self):
        return len(self._partitioned().pending_names())

    def window(self, start, end):
        """Committed rows with start <= battle_started_at <= end. Only the needed chunks are read when active."""
        return self.window_with_revision(start, end)[0]

    def window_with_revision(self, start, end):
        """(rows, revision key). The key is None for Schema 1 reads and whenever the index is not valid."""
        store = self._partitioned()
        if store.is_active():
            return store.window_consistent(start, end)
        rows = [row for row in self._load().values() if start <= row['battle_started_at'] <= end]
        return rows, None

    def revision_key(self):
        store = self._partitioned()
        return store.revision_key() if store.is_active() else None

    def work(self):
        """One bounded maintenance unit: a migration step, or one pending commit.

        Returns a report with 'kind' ('idle', 'migration' or 'commit'), a 'state', and 'more' (another unit is
        useful now). Callers bound their retries; a failed migration is retried only by a new trigger."""
        from . import migration
        store = self._partitioned()
        if not store.is_active():
            if not (store.pending_names() or os.path.lexists(self.path)):
                return {'kind': 'idle', 'state': 'empty', 'more': False}
            if self._migration is None:
                self._migration = migration.Migration(self.path, store, self.realm, self.account_id,
                                                      limit=migration.LEGACY_AUTOMATIC_LIMIT)
            state = self._migration.step()
            report = {'kind': 'migration', 'state': state, 'more': False}
            if state in ('failed', 'maintenance'):
                # Terminal for this trigger: a later login or result starts a new attempt, never a loop.
                report['reason'] = self._migration.error
                self._migration.close()
                self._migration = None
            elif state == 'done':
                self._migration = None
                report['more'] = bool(store.pending_names())
            else:
                report['more'] = True
            return report
        report = store.drain_one(self._check_owner)
        if report['state'] == 'maintenance':
            # The derived index is being rebuilt by bounded units; the pending row stays durable until it is valid.
            state = store.maintain()
            return {'kind': 'maintenance', 'state': state, 'remaining': report['remaining'],
                    'more': report['remaining'] > 0}
        report['kind'] = 'commit'
        # Pending work remaining is the only reason for another unit; busy and retry states count as retries.
        report['more'] = report['remaining'] > 0
        return report

    def close(self):
        """Releases any migration lock. Pending results stay on disk."""
        if self._migration is not None:
            self._migration.close()
            self._migration = None

    def export_schema1(self, target):
        """Rollback reconciliation: writes committed and pending results to a NEW Schema 1 file.

        Refuses to overwrite and never touches the source. A pending result that conflicts with a committed battle
        raises ValueError and is not exported silently."""
        store = self._partitioned()
        committed = store.load_all() if store.is_active() else list(self._load().values())
        by_arena = dict((row['arena_id'], row) for row in committed)
        pending = store.pending_rows()
        for row in pending:
            self._check_owner(row)
            known = by_arena.get(row['arena_id'])
            if known is None:
                by_arena[row['arena_id']] = row
            elif known != row:
                raise ValueError('pending result conflicts with a committed battle; reconcile manually')
        rows = sorted(by_arena.values(), key=lambda row: (row['battle_started_at'], row['arena_id']))
        raw = encode({'schema_version': 1, 'battles': rows})
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0)
        _make_dir(os.path.dirname(os.path.abspath(target)))
        descriptor = os.open(target, flags)
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        return {'battles': len(rows), 'pending_rows': len(pending),
                'sha256': hashlib.sha256(raw).hexdigest()}

    def _load(self):
        def validate(document):
            if (not isinstance(document, dict) or
                    models.integer(document.get('schema_version'), 'schema_version') != 1 or
                    not isinstance(document.get('battles'), list)):
                raise ValueError('unsupported history schema')
            rows = {}
            for data in document['battles']:
                row = self._legacy_record(data)
                key = row['arena_id']
                if key in rows:
                    raise ValueError('duplicate arena in history')
                rows[key] = row
            return rows
        return read_json(self.path, {}, validate)

    def load(self):
        store = self._partitioned()
        if store.is_active():
            return store.load_all()
        return list(self._load().values())

    def upsert(self, data, correction=False, legacy=False):
        return self.upsert_many([data], correction, legacy)[0]

    def upsert_many(self, results, correction=False, legacy=False):
        """Strict by default. legacy=True accepts Schema 1 shaped rows (structurally valid unknown fields kept),
        for migration-compatible corrections only. Native ingestion never uses it."""
        if type(correction) is not bool or type(legacy) is not bool:
            raise ValueError('invalid correction flag')
        normalize = self._legacy_record if legacy else self._record
        incoming = [normalize(data) for data in results]
        if not incoming:
            return []
        return self._activate_for_write().commit(incoming, correction, wait=True)

    @contextmanager
    def open_writer(self):
        """Synchronous writer over the active Schema 2 store: one lock for a sequence of saves."""
        from . import partitioned
        store = self._activate_for_write()
        lock = partitioned.try_lock(store.lock_path, wait=True)
        active = True
        try:
            store._recover_locked()

            def save(results):
                if not active:
                    raise ValueError('history writer is closed')
                return store.commit_locked([self._record(row) for row in results], False)

            yield save
        finally:
            active = False
            partitioned.unlock(lock)

    def _merge(self, old, incoming, correction):
        return records.merge(old, incoming, correction)


class Settings(object):
    def __init__(self, root):
        self.path = os.path.join(os.path.abspath(root), 'settings.json')

    def load(self):
        return read_json(self.path, {'values': {}}, self._validate)['values']

    @staticmethod
    def _validate(document):
        if (not isinstance(document, dict) or
                models.integer(document.get('schema_version'), 'schema_version') != 1 or
                not isinstance(document.get('values'), dict)):
            raise ValueError('invalid settings')
        encode(document)
        return document

    def save(self, values):
        document = self._validate({'schema_version': 1, 'values': values})
        with writer(self.path):
            self.load()
            write_json(self.path, document)
