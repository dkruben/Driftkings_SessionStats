"""Schema 2 physical store for one realm and account (Python 2.7 and 3).

Layout under history/<REALM>/<account>/:

  schema.json                  ACTIVATION MARKER. Written only after migration validation. Without it, readers and
                               writers use the Schema 1 battles.json file.
  staging.json                 STAGING MARKER. Written before any derived Schema 2 data for an unfinished migration.
                               Activated data without this marker and without schema.json is refused, never reset.
  partitions/YYYY-MM/NNNN.json AUTHORITATIVE chunks of full normalized rows (CHUNK_SIZE rows), month from UTC
                               battle_started_at. Unknown legacy fields are stored unchanged.
  index.json                   DERIVED. Epoch, revision, per-chunk [number, count, min, max, bytes] and a digest.
                               Valid only when it matches the chunk files exactly. (epoch, revision) identifies a
                               committed storage state for caches.
  keys/NN.json                 DERIVED. Battle-key map (arena_id -> {m, c, t}), 16 shards. Commits need it.
  rebuild.json, rebuild/       DERIVED, TEMPORARY. Bounded, resumable index and key maintenance (maintain()).
  journal.json                 RECOVERY ONLY. The batch being applied. Replay is idempotent.
  pending/<name>.json          DURABLE ACCEPTED, UNCOMMITTED results. Quarantined files go to rejected/.
  store.lock, migration.lock   Advisory locks (msvcrt on Windows, fcntl elsewhere).

Derived files are never read from a '.previous' copy. Authoritative chunks may be, for the Windows Python 2.7
publication window only.
"""
import binascii
import hashlib
import os
import shutil
import tempfile
import time

from . import models, records, storage

FORMAT = 2
CHUNK_SIZE = 256        # Default production chunk capacity (K256). Not a user-facing setting.
SHARDS = 16
MARKER = 'schema.json'
STAGING = 'staging.json'
INDEX = 'index.json'
JOURNAL = 'journal.json'
LOCK = 'store.lock'
PENDING = 'pending'
REJECTED = 'rejected'
PARTITIONS = 'partitions'
KEYS = 'keys'
REBUILD = 'rebuild.json'
PARTS = 'rebuild'


class LockBusy(Exception):
    pass


class StoreCorrupt(storage.CorruptData):
    """Persisted store data failed validation. Preserved for inspection; never overwritten by a retry."""
    pass


class StoreBusy(Exception):
    """A consistent read could not be taken because a writer holds the store. Temporary; the caller retries later."""
    pass


class Maintenance(Exception):
    """Commits need the derived index and keys, which are being rebuilt. The pending result stays durable."""
    pass


def month_of(seconds):
    moment = time.gmtime(seconds)
    return '%04d-%02d' % (moment.tm_year, moment.tm_mon)


def _digest(epoch, revision, months):
    return hashlib.sha256(storage.encode({'epoch': epoch, 'revision': revision, 'months': months})).hexdigest()


def _shard(arena):
    return (binascii.crc32(arena.encode('ascii')) & 0xffffffff) % SHARDS


def _new_epoch():
    return binascii.hexlify(os.urandom(8)).decode('ascii')


def _check_format(document):
    if not isinstance(document, dict) or document.get('format') != FORMAT:
        raise ValueError('unsupported schema 2 document')
    return document


def _load_doc(path):
    """Validated document, or None when absent. Publication-window fallback to '.previous' is allowed.

    Used for authoritative documents (chunks, the journal). Raises storage.CorruptData when present but invalid."""
    return storage.read_json(path, None, _check_format)


def _load_primary(path):
    """Validated document at the primary path only. A missing primary file is None, never a '.previous' copy."""
    raw = storage._read_bytes(path)
    if raw is None:
        return None
    try:
        return _check_format(storage.decode(raw))
    except (ValueError, TypeError, KeyError, OverflowError) as error:
        raise storage.CorruptData('%s: %s' % (path, error))


def publish(path, raw):
    """fsync a temporary file in the same folder, then replace (two renames on Windows Python 2.7)."""
    folder = os.path.dirname(path)
    storage._make_dir(folder)
    handle, temporary = tempfile.mkstemp(dir=folder, prefix='.dss-', suffix='.tmp')
    try:
        with os.fdopen(handle, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        storage._replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def try_lock(path, wait=False):
    """Advisory lock on a dedicated file. Non-blocking unless wait=True. Raises LockBusy when not acquired."""
    storage._make_dir(os.path.dirname(path))
    stream = open(path, 'a+b')
    stream.seek(0)
    try:
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK if wait else msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (IOError, OSError):
        stream.close()
        raise LockBusy(path)
    return stream


def unlock(stream):
    try:
        stream.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
    finally:
        stream.close()


class Partitioned(object):
    """Schema 2 store. Methods named *_locked require the caller to hold the store lock."""

    def __init__(self, folder, realm, account_id):
        self.folder = folder
        self.realm = realm
        self.account_id = account_id
        self.lock_path = os.path.join(folder, LOCK)
        self.migration_lock_path = os.path.join(folder, 'migration.lock')
        self.marker_path = os.path.join(folder, MARKER)
        self.staging_path = os.path.join(folder, STAGING)
        self.index_path = os.path.join(folder, INDEX)
        self.journal_path = os.path.join(folder, JOURNAL)
        self.partitions_dir = os.path.join(folder, PARTITIONS)
        self.keys_dir = os.path.join(folder, KEYS)
        self.rebuild_path = os.path.join(folder, REBUILD)
        self.parts_dir = os.path.join(folder, PARTS)
        self.pending_dir = os.path.join(folder, PENDING)
        self.rejected_dir = os.path.join(folder, REJECTED)
        self.reads = 0           # chunk files read by this instance (diagnostic; tests and measurements)

    # ---- activation and staging -----------------------------------------------------------------------
    def has_derived(self):
        return (os.path.isdir(self.partitions_dir) or os.path.isdir(self.keys_dir) or
                os.path.lexists(self.index_path))

    def is_staging(self):
        try:
            return _load_primary(self.staging_path) is not None
        except storage.CorruptData as error:
            raise StoreCorrupt('staging marker unreadable: %s' % error)

    def is_active(self):
        """True only when the activation marker is present and valid.

        A corrupt marker is an error. A missing marker with derived data and no staging marker means the activation
        was lost: that is refused, never reset, because committed battles may exist there."""
        try:
            document = _load_primary(self.marker_path)
        except storage.CorruptData as error:
            raise StoreCorrupt('activation marker unreadable: %s' % error)
        if document is None:
            if self.has_derived() and not self.is_staging():
                raise StoreCorrupt('derived data without activation or staging marker; not reset')
            return False
        if document.get('state') != 'active' or document.get('schema_version') != 2:
            raise StoreCorrupt('activation marker invalid')
        return True

    def begin_staging_locked(self):
        publish(self.staging_path, storage.encode({'format': FORMAT, 'state': 'staging'}))

    def activate_locked(self, metadata):
        """Caller holds the lock and has validated the staged data. The marker is the activation point."""
        document = dict(metadata, format=FORMAT, schema_version=2, state='active')
        publish(self.marker_path, storage.encode(document))
        if os.path.lexists(self.staging_path):
            os.unlink(self.staging_path)

    def discard_derived_locked(self):
        """Removes staged, non-authoritative data. Refuses on an activated store. Never touches pending/ or rejected/."""
        if self.is_active():
            raise StoreCorrupt('refusing to discard an activated store')
        for path in (self.partitions_dir, self.keys_dir, self.parts_dir):
            if os.path.isdir(path):
                shutil.rmtree(path)
        for path in (self.index_path, self.index_path + '.previous', self.journal_path,
                     self.journal_path + '.previous', self.rebuild_path, self.rebuild_path + '.previous'):
            if os.path.lexists(path):
                os.unlink(path)

    def initialize_empty_locked(self):
        """Creates an empty, valid index and empty key shards for a new or freshly reset store."""
        for shard in range(SHARDS):
            self._keys_write(shard, {})
        self._write_index_locked({}, _new_epoch(), 1)

    # ---- chunks -----------------------------------------------------------------------------------------
    def _chunk_path(self, month, number):
        return os.path.join(self.partitions_dir, month, '%04d.json' % number)

    def _chunk_size(self, month, number):
        path = self._chunk_path(month, number)
        if not os.path.isfile(path):
            path = path + '.previous'
        return os.path.getsize(path)

    def _read_chunk(self, month, number):
        self.reads += 1
        try:
            document = _load_doc(self._chunk_path(month, number))
        except storage.CorruptData as error:
            raise StoreCorrupt('chunk unreadable: %s' % error)
        if document is None or not isinstance(document.get('rows'), list):
            raise StoreCorrupt('missing or invalid chunk %s/%04d' % (month, number))
        return document['rows']

    def _write_chunk(self, month, number, rows):
        times = [row['battle_started_at'] for row in rows]
        low = min(times) if times else None
        high = max(times) if times else None
        raw = storage.encode({'format': FORMAT, 'rows': rows, 'count': len(rows), 'min': low, 'max': high})
        publish(self._chunk_path(month, number), raw)
        return [number, len(rows), low, high, len(raw)]

    def _chunk_files(self):
        found = set()
        if os.path.isdir(self.partitions_dir):
            for month in os.listdir(self.partitions_dir):
                folder = os.path.join(self.partitions_dir, month)
                if not os.path.isdir(folder):
                    continue
                for name in os.listdir(folder):
                    base = name[:-len('.previous')] if name.endswith('.json.previous') else name
                    if base.endswith('.json') and base[:-5].isdigit():
                        found.add((month, int(base[:-5])))
        return sorted(found)

    # ---- index ------------------------------------------------------------------------------------------
    def _index_document(self):
        """Validated index document from the primary path, or None when absent, unreadable or inconsistent."""
        try:
            document = _load_primary(self.index_path)
        except storage.CorruptData:
            return None
        if document is None:
            return None
        epoch, revision, months = document.get('epoch'), document.get('revision'), document.get('months')
        if (not isinstance(epoch, models.TEXT) or type(revision) not in models.INTEGER or
                not isinstance(months, dict) or document.get('digest') != _digest(epoch, revision, months)):
            return None
        return document

    def _index_meta_any(self):
        """(epoch, revision) of the stored index even when it is not valid, so a new epoch can be issued."""
        try:
            document = _load_primary(self.index_path)
        except storage.CorruptData:
            return None, 0
        if document is None or not isinstance(document.get('epoch'), models.TEXT) or \
                type(document.get('revision')) not in models.INTEGER:
            return None, 0
        return document['epoch'], document['revision']

    def _verified_meta(self):
        """(epoch, revision, months) when the index matches the chunk files exactly, else None.

        A None result means: read by full scan of the chunks, never by the index."""
        document = self._index_document()
        if document is None:
            return None
        months = document['months']
        listed = []
        try:
            for month in months:
                for number, count, low, high, size in months[month]['chunks']:
                    path = self._chunk_path(month, number)
                    if not (os.path.isfile(path) or os.path.isfile(path + '.previous')):
                        return None
                    if self._chunk_size(month, number) != size:
                        return None
                    listed.append((month, number))
        except (KeyError, TypeError, ValueError):
            return None
        if sorted(listed) != self._chunk_files():
            return None
        return document['epoch'], document['revision'], months

    def revision_key(self):
        """(epoch, revision) of the committed state, or None when the index is not valid."""
        meta = self._verified_meta()
        return None if meta is None else (meta[0], meta[1])

    def _write_index_locked(self, months, epoch, revision):
        publish(self.index_path, storage.encode({'format': FORMAT, 'epoch': epoch, 'revision': revision,
                                                 'months': months, 'digest': _digest(epoch, revision, months)}))

    def _remove_index_locked(self):
        for path in (self.index_path, self.index_path + '.previous'):
            if os.path.lexists(path):
                os.unlink(path)

    @staticmethod
    def _put_entry(months, month, entry):
        chunks = [c for c in months.get(month, {}).get('chunks', []) if c[0] != entry[0]]
        chunks.append(entry)
        chunks.sort()
        months[month] = {'chunks': chunks}

    # ---- keys -------------------------------------------------------------------------------------------
    def _shard_path(self, shard):
        return os.path.join(self.keys_dir, '%02d.json' % shard)

    def _keys_read(self, shard):
        try:
            document = _load_primary(self._shard_path(shard))
        except storage.CorruptData as error:
            raise StoreCorrupt('key shard unreadable: %s' % error)
        if document is None or not isinstance(document.get('keys'), dict):
            raise StoreCorrupt('missing key shard %02d' % shard)
        return document['keys']

    def _keys_write(self, shard, keys):
        publish(self._shard_path(shard), storage.encode({'format': FORMAT, 'keys': keys}))

    def _keys_valid(self):
        try:
            for shard in range(SHARDS):
                self._keys_read(shard)
        except StoreCorrupt:
            return False
        return True

    def derived_valid(self):
        return self._verified_meta() is not None and self._keys_valid()

    def _lookup(self, arena):
        hit = self._keys_read(_shard(arena)).get(arena)
        if hit is None:
            return None
        for row in self._read_chunk(hit['m'], hit['c']):
            if row.get('arena_id') == arena:
                return row
        raise StoreCorrupt('key without row for arena')

    # ---- reads ------------------------------------------------------------------------------------------
    def load_all(self):
        """Every committed row. Used by export and maintenance only, never by a period query."""
        rows = []
        for month, number in self._chunk_files():
            rows.extend(self._read_chunk(month, number))
        return rows

    def _window_rows(self, start, end, meta):
        first, last = month_of(start), month_of(end)
        listed = {}
        if meta is not None:
            for month, body in meta[2].items():
                for number, count, low, high, size in body['chunks']:
                    listed[(month, number)] = (count, low, high)
        out = []
        for month, number in self._chunk_files():
            if month < first or month > last:
                continue
            if meta is not None:
                count, low, high = listed[(month, number)]
                if count == 0 or high < start or low > end:
                    continue                  # the chunk cannot contain a battle in [start, end]
            for row in self._read_chunk(month, number):
                if start <= row['battle_started_at'] <= end:
                    out.append(row)
        return out

    def _read_locked(self, read, attempts=3):
        """Runs read() under the store lock. Never waits: a writer holding the lock raises StoreBusy after attempts."""
        for _ in range(attempts):
            try:
                lock = try_lock(self.lock_path)
            except LockBusy:
                continue
            try:
                return read()
            finally:
                unlock(lock)
        raise StoreBusy('history is being written; retry shortly')

    def window_consistent(self, start, end):
        """Rows with start <= battle_started_at <= end, and the committed revision key they were read under.

        Reads only the chunks whose month and [min, max] range can overlap the window. The index is used for
        pruning only when it is valid; otherwise every chunk of the window's months is read."""
        def read():
            meta = self._verified_meta()
            rows = self._window_rows(start, end, meta)
            return rows, (None if meta is None else (meta[0], meta[1]))
        return self._read_locked(read)

    # ---- journal, apply and recovery ----------------------------------------------------------------------
    def _clear_journal(self):
        for path in (self.journal_path, self.journal_path + '.previous'):
            if os.path.lexists(path):
                os.unlink(path)

    def _month_numbers(self, month, dirty):
        numbers = [n for m, n in self._chunk_files() if m == month]
        numbers += [n for m, n in dirty if m == month]
        return sorted(set(numbers))

    def _chunk_rows(self, month, number, dirty):
        key = (month, number)
        if key not in dirty:
            dirty[key] = self._read_chunk(month, number)
            dirty.changed.discard(key)
        return dirty[key]

    def _find_in_month(self, arena, month, dirty):
        for number in self._month_numbers(month, dirty):
            for row in self._chunk_rows(month, number, dirty):
                if row.get('arena_id') == arena:
                    return month, number
        return None

    def _apply(self, batch, replay=False):
        """Writes a batch of final rows: insert new battles, replace existing ones. Idempotent.

        Caller holds the lock. Order: chunks, then index and keys. With valid derived data, keys decide placement.
        Without it (replay during maintenance), the chunks are written and the index is removed, so no stale index
        can describe them; a scan of the month finds rows already written."""
        meta = self._verified_meta()
        use_keys = meta is not None and self._keys_valid()
        if not use_keys and not replay:
            raise Maintenance('derived index requires maintenance')
        if use_keys:
            epoch, revision, months = meta[0], meta[1], dict(meta[2])
        else:
            epoch, revision = self._index_meta_any()
            months = {}
        dirty = _Dirty()
        last = {}
        keys_out = {}
        for row in batch:
            arena = row['arena_id']
            month = month_of(row['battle_started_at'])
            hit = None
            if use_keys:
                entry = self._keys_read(_shard(arena)).get(arena)
                if entry is not None:
                    hit = (entry['m'], entry['c'])
            else:
                hit = self._find_in_month(arena, month, dirty)
            if hit is not None:
                rows = self._chunk_rows(hit[0], hit[1], dirty)
                for index, old in enumerate(rows):
                    if old.get('arena_id') == arena:
                        rows[index] = row
                        break
                else:
                    raise StoreCorrupt('key without row during apply')
                dirty.changed.add(hit)
                keys_out[arena] = {'m': hit[0], 'c': hit[1], 't': row['battle_started_at']}
                continue
            if month not in last:
                numbers = self._month_numbers(month, dirty)
                last[month] = numbers[-1] if numbers else 0
            number = last[month]
            if number == 0:
                number = 1
                rows = []
                dirty[(month, number)] = rows
            else:
                rows = self._chunk_rows(month, number, dirty)
                if len(rows) >= CHUNK_SIZE:
                    number += 1
                    rows = []
                    dirty[(month, number)] = rows
            last[month] = number
            rows.append(row)
            dirty.changed.add((month, number))
            keys_out[arena] = {'m': month, 'c': number, 't': row['battle_started_at']}

        for month, number in sorted(dirty.changed):
            entry = self._write_chunk(month, number, dirty[(month, number)])
            self._put_entry(months, month, entry)
        if use_keys:
            self._write_index_locked(months, epoch, revision + 1)
            by_shard = {}
            for arena, entry in keys_out.items():
                by_shard.setdefault(_shard(arena), {})[arena] = entry
            for shard in sorted(by_shard):
                current = self._keys_read(shard)
                current.update(by_shard[shard])
                self._keys_write(shard, current)
        else:
            self._remove_index_locked()

    def _journaled_apply(self, rows, replay=False):
        publish(self.journal_path, storage.encode({'format': FORMAT, 'rows': rows}))
        self._apply(rows, replay=replay)
        self._clear_journal()

    def _sweep_temporaries_locked(self):
        """Removes temporary files left by an interrupted publication. They are never read as data."""
        folders = [self.folder, self.keys_dir, self.pending_dir, self.parts_dir]
        if os.path.isdir(self.partitions_dir):
            folders.extend(os.path.join(self.partitions_dir, m) for m in os.listdir(self.partitions_dir))
        for folder in folders:
            if not os.path.isdir(folder):
                continue
            for name in os.listdir(folder):
                if name.startswith('.dss-') and name.endswith('.tmp') and os.path.isfile(os.path.join(folder, name)):
                    os.unlink(os.path.join(folder, name))

    def _recover_locked(self):
        """Replays an interrupted batch. Never rebuilds derived data here: that is bounded maintenance."""
        self._sweep_temporaries_locked()
        if os.path.lexists(self.journal_path) or os.path.lexists(self.journal_path + '.previous'):
            try:
                document = _load_doc(self.journal_path)
            except storage.CorruptData:
                document = None
            if document is None or not isinstance(document.get('rows'), list):
                self._clear_journal()            # unreadable: nothing was applied (the journal is written first)
            else:
                self._apply(document['rows'], replay=True)
                self._clear_journal()

    # ---- commits ------------------------------------------------------------------------------------------
    def commit_locked(self, incoming, correction=False):
        """Applies incoming rows with the shared merge rules. Caller holds the lock and has recovered.

        Returns one status per row. Raises records.ResultConflict (with .index) before any change, and Maintenance
        when the derived index is being rebuilt."""
        if not self.derived_valid():
            raise Maintenance('derived index requires maintenance')
        changes = {}
        statuses = []
        for index, row in enumerate(incoming):
            arena = row['arena_id']
            old = changes[arena] if arena in changes else self._lookup(arena)
            try:
                status, merged = records.merge(old, row, correction)
            except records.ResultConflict as error:
                error.index = index
                raise
            statuses.append(status)
            if status != 'duplicate':
                changes[arena] = merged
        if changes:
            self._journaled_apply(list(changes.values()))
        return statuses

    def commit(self, incoming, correction=False, wait=False):
        lock = try_lock(self.lock_path, wait=wait)
        try:
            self._recover_locked()
            return self.commit_locked(incoming, correction)
        finally:
            unlock(lock)

    def stage_locked(self, rows):
        """Migration staging: inserts validated source rows. Requires a valid index and keys (see initialize_empty)."""
        self._journaled_apply(rows)

    # ---- bounded maintenance: resumable index and key rebuild -----------------------------------------------
    def _rebuild_state(self):
        try:
            return _load_doc(self.rebuild_path)
        except storage.CorruptData:
            return None

    def _clear_rebuild_locked(self):
        for path in (self.rebuild_path, self.rebuild_path + '.previous'):
            if os.path.lexists(path):
                os.unlink(path)
        if os.path.isdir(self.parts_dir):
            shutil.rmtree(self.parts_dir)

    def _start_rebuild_locked(self):
        """Makes derived data unavailable for commits, then records the chunk snapshot the rebuild works from."""
        self._remove_index_locked()
        self._clear_rebuild_locked()
        files = [[month, number, self._chunk_size(month, number)] for month, number in self._chunk_files()]
        state = {'format': FORMAT, 'phase': 'scan', 'cursor': 0, 'files': files, 'epoch': _new_epoch()}
        publish(self.rebuild_path, storage.encode(state))
        return state

    def _rebuild_consistent(self, state):
        """True when the snapshot still matches the chunk files exactly. Any other change restarts the rebuild."""
        try:
            current = [[month, number, self._chunk_size(month, number)] for month, number in self._chunk_files()]
        except OSError:
            return False
        return current == state.get('files')

    def _part_path(self, month, number):
        return os.path.join(self.parts_dir, '%s.%04d.json' % (month, number))

    def _shard_part_path(self, month, number, shard):
        return os.path.join(self.parts_dir, '%s.%04d.s%02d.json' % (month, number, shard))

    def _write_parts(self, month, number, size, rows):
        times = [row['battle_started_at'] for row in rows]
        entry = [number, len(rows), min(times) if times else None, max(times) if times else None, size]
        publish(self._part_path(month, number), storage.encode({'format': FORMAT, 'entry': entry}))
        shards = {}
        for row in rows:
            arena = row['arena_id']
            bucket = shards.setdefault(_shard(arena), {})
            if arena in bucket:
                raise StoreCorrupt('duplicate battle identity within a chunk')
            bucket[arena] = {'m': month, 'c': number, 't': row['battle_started_at']}
        for shard in range(SHARDS):
            publish(self._shard_part_path(month, number, shard),
                    storage.encode({'format': FORMAT, 'keys': shards.get(shard, {})}))

    def _maintain_locked(self):
        """One bounded unit: scan one chunk, or rebuild one key shard, or write the index. Returns a state name."""
        if self.derived_valid():
            self._clear_rebuild_locked()
            return 'done'
        state = self._rebuild_state()
        if state is None or not self._rebuild_consistent(state):
            self._start_rebuild_locked()
            return 'progress'
        if state['phase'] == 'scan':
            cursor = state['cursor']
            if cursor < len(state['files']):
                month, number, size = state['files'][cursor]
                if self._chunk_size(month, number) != size:
                    self._start_rebuild_locked()
                    return 'progress'
                self._write_parts(month, number, size, self._read_chunk(month, number))
                state['cursor'] = cursor + 1
            else:
                state.update(phase='keys', cursor=0)
            publish(self.rebuild_path, storage.encode(state))
            return 'progress'
        if state['phase'] == 'keys':
            shard = state['cursor']
            if shard < SHARDS:
                merged = {}
                for month, number, size in state['files']:
                    try:
                        document = _load_doc(self._shard_part_path(month, number, shard))
                    except storage.CorruptData as error:
                        raise StoreCorrupt('rebuild part unreadable: %s' % error)
                    if document is None:
                        raise StoreCorrupt('missing rebuild part')
                    for arena, entry in document['keys'].items():
                        if arena in merged:
                            raise StoreCorrupt('duplicate battle identity across chunks')
                        merged[arena] = entry
                self._keys_write(shard, merged)
                state['cursor'] = shard + 1
            else:
                state.update(phase='index', cursor=0)
            publish(self.rebuild_path, storage.encode(state))
            return 'progress'
        if state['phase'] == 'index':
            months = {}
            for month, number, size in state['files']:
                try:
                    document = _load_doc(self._part_path(month, number))
                except storage.CorruptData as error:
                    raise StoreCorrupt('rebuild header unreadable: %s' % error)
                if document is None:
                    raise StoreCorrupt('missing rebuild header')
                self._put_entry(months, month, document['entry'])
            self._write_index_locked(months, state['epoch'], 1)
            self._clear_rebuild_locked()
            return 'done'
        raise StoreCorrupt('unknown rebuild phase')

    def maintain(self):
        """Bounded maintenance unit for a scheduled callback. Never waits for the lock.

        Returns 'progress', 'done' or 'busy'. An interrupted rebuild resumes from its stored phase and cursor."""
        try:
            lock = try_lock(self.lock_path)
        except LockBusy:
            return 'busy'
        try:
            self._recover_locked()
            return self._maintain_locked()
        finally:
            unlock(lock)

    def maintain_to_completion(self, limit=100000):
        """Maintenance API only (synchronous writes and explicit tools). Production uses bounded maintain() units."""
        lock = try_lock(self.lock_path, wait=True)
        try:
            self._recover_locked()
            for _ in range(limit):
                if self._maintain_locked() == 'done':
                    return
        finally:
            unlock(lock)
        raise StoreCorrupt('maintenance did not finish')

    # ---- pending spool --------------------------------------------------------------------------------------
    def spool(self, row):
        """Durably accepts one normalized row (fsynced before returning). Returns the pending name."""
        name = '%020d-%s.json' % (int(time.time() * 1000000), binascii.hexlify(os.urandom(6)).decode('ascii'))
        publish(os.path.join(self.pending_dir, name), storage.encode({'format': FORMAT, 'row': row}))
        return name

    def pending_names(self):
        if not os.path.isdir(self.pending_dir):
            return []
        return sorted(n for n in os.listdir(self.pending_dir) if n.endswith('.json'))

    def pending_rows(self):
        rows = []
        for name in self.pending_names():
            document = _load_doc(os.path.join(self.pending_dir, name))
            rows.append(document['row'])
        return rows

    def _quarantine(self, name):
        storage._make_dir(self.rejected_dir)
        os.rename(os.path.join(self.pending_dir, name), os.path.join(self.rejected_dir, name))

    def drain_one(self, check_owner):
        """One bounded unit: commits the oldest pending row. Never waits for the lock.

        States: 'empty', 'busy', 'maintenance' (derived index rebuilding; the row stays pending), 'committed',
        'conflict' and 'rejected' (both quarantined), 'retry' (kept on disk for the next unit)."""
        names = self.pending_names()
        if not names:
            return {'state': 'empty', 'remaining': 0}
        try:
            lock = try_lock(self.lock_path)
        except LockBusy:
            return {'state': 'busy', 'remaining': len(names)}
        report = {'state': 'retry'}
        try:
            try:
                self._recover_locked()
            except (StoreCorrupt, storage.CorruptData, IOError, OSError) as error:
                return {'state': 'retry', 'reason': type(error).__name__, 'remaining': len(names)}
            name = names[0]
            path = os.path.join(self.pending_dir, name)
            try:
                document = _load_doc(path)
                row = document['row']
                check_owner(row)
            except (storage.CorruptData, KeyError, TypeError, ValueError):
                self._quarantine(name)
                report = {'state': 'rejected'}
            else:
                try:
                    statuses = self.commit_locked([row])
                except Maintenance:
                    report = {'state': 'maintenance'}
                except records.ResultConflict as error:
                    self._quarantine(name)
                    report = {'state': 'conflict', 'arena': row['arena_id'], 'field': error.field}
                except (StoreCorrupt, IOError, OSError) as error:
                    report = {'state': 'retry', 'reason': type(error).__name__}
                else:
                    os.unlink(path)              # removed only after the commit or a confirmed duplicate
                    report = {'state': 'committed', 'status': statuses[0], 'arena': row['arena_id']}
        finally:
            unlock(lock)
        report['remaining'] = len(self.pending_names())
        return report


class _Dirty(dict):
    """Chunk contents loaded or created during one apply, with the set of chunks that changed."""

    def __init__(self):
        dict.__init__(self)
        self.changed = set()
