"""Account-scoped result collection, independent of the GUI and transport."""
import logging
import time
from timeit import default_timer

from . import models, storage
from .battle_adapter import IgnoredResult
from .sessions import Sessions

LOG = logging.getLogger('[Driftkings SessionStats]')
# Consecutive retries of a busy or failed unit before the collector waits for a new trigger (login or result).
RETRY_LIMIT = 5
# Delays in seconds for successive busy or failed units. The host callback scheduler applies them.
RETRY_DELAYS = (0.5, 1.0, 2.0, 4.0, 8.0)


class BattleCollector(object):
    def __init__(self, root, adapter, schedule, cancel, replay_active, clock=None, economic_probe=None,
                 economic_adapter=None):
        self.root = root
        self.adapter = adapter
        self.economic_probe = economic_probe
        # Optional (row, reusable) -> (row, outcome). Failures are contained; None keeps the battle unchanged.
        self.economic_adapter = economic_adapter
        self.schedule = schedule
        self.cancel = cancel
        self.replay_active = replay_active
        self.clock = clock or time.time
        self.sessions = Sessions(self.clock())
        self.owner = None
        self._observed_owner = None
        self._live_arenas = set()
        self._latest_arena = None
        self._event = None
        self._service_id = None
        self._listener_generation = None
        self._listener = None
        self._generation = 0
        self._scheduled = None
        self._store = None
        self._retries = 0
        self.on_commit = None

    def diagnostic(self, marker, detail='', *args):
        realm = self.owner[0] if self.owner else None
        LOG.info('%s generation=%s realm=%s ' + detail,
                 marker, self._generation, realm, *args)

    def login(self, realm, account_id, event, service_id=None, reason='login'):
        owner = models.realm_id(realm), models.identifier(account_id, 'account_id')
        if owner != self.owner:
            self.logout()
            if owner != self._observed_owner:
                self._live_arenas.clear()
                self._latest_arena = None
            self._observed_owner = self.owner = owner
            self._store = storage.History(self.root, *self.owner)
            self.diagnostic('Account context established', 'context=account account_validated=yes')
        self.bind(event, service_id, reason)
        # Hangar entry schedules nothing by itself. Work is scheduled only for durable pending results left by an
        # earlier session (or the one that just arrived). A legacy history stays readable until then.
        if self._store is not None and self._store.pending_count():
            self._schedule()

    def bind(self, event, service_id=None, reason='bind'):
        if self.owner is None:
            self.diagnostic('Results listener skipped', 'reason=no_account trigger=%s service=%s event=%s',
                            reason, service_id, id(event))
            return
        if event is not self._event:
            self._unbind(reason)
            generation = self._generation

            def receive(reusable, controller, _window):
                self.diagnostic('Result event received', 'listener_generation=%s event=%s',
                                generation, id(event))
                if generation == self._generation and self._listener is receive:
                    self._receive(reusable, controller)
                else:
                    self.diagnostic('Result excluded', 'reason=stale_listener listener_generation=%s',
                                    generation)

            self._event, self._listener = event, receive
            self._listener_generation = generation
        self._service_id = service_id
        before = self._listener in event
        if not before:
            try:
                event += self._listener
            except Exception:
                self.diagnostic('Results listener subscription failed',
                                'service=%s event=%s before=%s after=%s reason=%s',
                                service_id, id(event), before, self._listener in event, reason)
                raise
        self.diagnostic('Results listener subscribed',
                        'service=%s event=%s before=%s after=%s reason=%s outcome=%s',
                        service_id, id(event), before, self._listener in event, reason,
                        'already_present' if before else 'added')

    def _unbind(self, reason):
        event, listener = self._event, self._listener
        service_id, self._service_id = self._service_id, None
        generation, self._listener_generation = self._listener_generation, None
        self._event = self._listener = None
        if event is not None:
            before = listener in event
            outcome = 'removed' if before else 'already_absent'
            try:
                event -= listener
            except Exception:
                outcome = 'failed'
                raise
            finally:
                self.diagnostic('Results listener unsubscribed',
                                'service=%s event=%s before=%s after=%s reason=%s outcome=%s listener_generation=%s',
                                service_id, id(event), before, listener in event, reason, outcome,
                                generation)

    def observe_arena(self, arena_id, replay_or_observer):
        arena = models.identifier(arena_id, 'arena_id')
        if replay_or_observer:
            self._live_arenas.discard(arena)
            self.diagnostic('Replay or observer arena excluded', 'arena=%s', arena)
        elif self.owner is not None:
            self._live_arenas.add(arena)
            self._latest_arena = arena
            self.diagnostic('Arena observed', 'arena=%s', arena)

    def _receive(self, reusable, controller):
        started = default_timer()
        arena = None
        try:
            arena = models.identifier(reusable.arenaUniqueID, 'arena_id')
            self.diagnostic('Result identity resolved', 'arena=%s latest_live_arena=%s',
                            arena, self._latest_arena)
            replay = self.replay_active()
            if replay or arena not in self._live_arenas:
                self.diagnostic('Result excluded', 'arena=%s reason=%s',
                                arena, 'replay_active' if replay else 'unknown_arena')
                return
            self.diagnostic('Result provenance validated', 'arena=%s', arena)
            normalize_started = default_timer()
            row = self.adapter.normalize(reusable, controller, self.owner, self.clock())
            self._observe_economics(row, reusable, controller)
            row = self._adapt_economics(row, reusable)
            normalize_ms = (default_timer() - normalize_started) * 1000
            if row['damage_received'] is None:
                LOG.debug('Field unavailable: damage_received')
            try:
                self._store.accept(row)              # durable before acknowledgement; committed later, one per unit
            except Exception as error:
                LOG.warning('Result not durably accepted generation=%s arena=%s (%s)',
                            self._generation, arena, type(error).__name__)
                return
            self.diagnostic('Result accepted', 'arena=%s account_match=yes mode=%s durable=yes',
                            arena, row['battle_mode'])
            self.diagnostic('Result normalized', 'arena=%s vehicle=%s '
                     'battle_started_at=%s result_received_at=%s duration=%s normalize_ms=%.2f',
                     arena, row['vehicle_id'], row['battle_started_at'],
                     row['result_received_at'], row['battle_duration'],
                     normalize_ms)
            self._schedule()
        except IgnoredResult as error:
            self.diagnostic('Result excluded', 'arena=%s reason=%s', arena, error)
        except Exception as error:
            LOG.warning('Result validation or scheduling failed generation=%s arena=%s (%s)',
                        self._generation, arena, type(error).__name__)
        finally:
            self.diagnostic('Result callback', 'arena=%s elapsed_ms=%.2f', arena,
                     (default_timer() - started) * 1000)

    def _observe_economics(self, row, reusable, controller):
        """Optional owner-activated diagnostic. Runs only after validation and never affects the accepted result."""
        probe = self.economic_probe
        if probe is None:
            return
        try:
            outcome = probe.observe(row, reusable, controller)
            self.diagnostic('Economic diagnostic', 'outcome=%s', outcome)
        except Exception as error:
            self.diagnostic('Economic diagnostic not written', 'reason=%s', type(error).__name__)

    def _adapt_economics(self, row, reusable):
        """Native economic values for null fields. Any failure keeps the validated row and the battle is still stored."""
        adapter = self.economic_adapter
        if adapter is None:
            return row
        try:
            updated, outcome = adapter(row, reusable)
        except Exception as error:
            self.diagnostic('Native economics not applied', 'reason=%s', type(error).__name__)
            return row
        self.diagnostic('Native economics', 'arena=%s outcome=%s', row['arena_id'], outcome)
        return updated

    def _schedule(self, delay=0):
        if self._scheduled is not None or self._store is None:
            return
        generation = self._generation

        def unit():
            if generation == self._generation:
                self._scheduled = None
                self._work()

        self._scheduled = self.schedule(unit, delay) if delay else self.schedule(unit)
        self.diagnostic('Persistence scheduled', 'queue=durable delay=%s', delay)

    def _work(self):
        """Scheduled callback: one bounded unit, then the next unit if more work is useful."""
        report = self._unit()
        if report is not None and report.get('more'):
            delay = 0
            if report.get('state') in ('busy', 'retry') and self._retries:
                delay = RETRY_DELAYS[min(self._retries, len(RETRY_DELAYS)) - 1]
            self._schedule(delay)

    def _flush(self, limit=10000):
        """Synchronous drain for tests and maintenance only. Production runs one unit per scheduled callback."""
        for _ in range(limit):
            report = self._unit()
            if report is None or not report.get('more'):
                break

    def _unit(self):
        """One bounded unit: a migration step or one pending commit. Never waits on a lock. Returns its report."""
        store = self._store
        if store is None:
            return None
        try:
            self.diagnostic('Persistence started', 'retries=%d', self._retries)
            started = default_timer()
            report = store.work()
            unit_ms = (default_timer() - started) * 1000
        except Exception as error:
            LOG.warning('Persistence unit failed generation=%s (%s); results retained on disk',
                        self._generation, type(error).__name__)
            return None
        kind, state = report.get('kind'), report.get('state')
        # load_ms covers store preparation, recovery and validation for this unit; commit_ms is the whole unit.
        self.diagnostic('Persistence unit prepared', 'kind=%s state=%s load_ms=%.2f', kind, state, unit_ms)
        if kind == 'migration':
            self.diagnostic('Schema migration step', 'state=%s', state)
        if kind == 'commit' and state == 'committed':
            self._retries = 0
            wrote = report['status'] != 'duplicate'
            self.diagnostic('Result commit', 'arena=%s write=%s commit_ms=%.2f status=%s', report['arena'],
                            'yes' if wrote else 'no', unit_ms, report['status'])
            if wrote and self.on_commit is not None:
                try:
                    self.on_commit(self.owner)
                except Exception as error:
                    LOG.warning('Commit observer failed (%s)', type(error).__name__)
        elif kind == 'commit' and state == 'conflict':
            self._retries = 0
            LOG.warning('Conflicting result rejected arena=%s (field %s)', report['arena'], report['field'])
        elif kind == 'commit' and state == 'rejected':
            self._retries = 0
            LOG.warning('Invalid pending result quarantined (%s)', report.get('reason'))
        elif kind == 'migration' and state == 'failed':
            self._retries = 0
            LOG.warning('Schema migration failed (%s); results retained on disk', report.get('reason'))
        elif kind == 'migration' and state == 'maintenance':
            self._retries = 0
            LOG.warning('Schema migration needs explicit maintenance (%s); Schema 1 history stays readable',
                        report.get('reason'))
        elif state in ('busy', 'retry'):
            self._retries += 1
            if self._retries > RETRY_LIMIT:
                self._retries = 0
                report['more'] = False
                LOG.warning('Persistence retry limit reached generation=%s; results retained on disk',
                            self._generation)
        else:
            self._retries = 0
        return report

    def logout(self):
        if self.owner is not None:
            self.diagnostic('Logout', 'context=account')
        self._generation += 1
        self.owner = None
        try:
            self._unbind("logout")
        except Exception as error:
            LOG.warning('Could not remove result subscription (%s)', type(error).__name__)
        handle, self._scheduled = self._scheduled, None
        if handle is not None:
            try:
                self.cancel(handle)
            except Exception as error:
                LOG.warning('Could not cancel result callback (%s)', type(error).__name__)
        store, self._store = self._store, None
        self._retries = 0
        if store is not None:
            try:
                store.close()
            except Exception as error:
                LOG.warning('Could not release migration state (%s)', type(error).__name__)

    def close(self):
        self.logout()
        self._observed_owner = None
        self._live_arenas.clear()
        self.diagnostic('Collector disposed')
