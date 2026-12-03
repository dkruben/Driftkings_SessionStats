import logging
import os
import shutil
import tempfile
import unittest
from collections import namedtuple

from driftkings_sessionstats.data import partitioned, storage
from driftkings_sessionstats.statistics import sessions
from driftkings_sessionstats.native.battle_adapter import BattleAdapter, IgnoredResult
from driftkings_sessionstats.core.collector import BattleCollector
from driftkings_sessionstats.core.log import LOG
from fixtures import NOW

Bundle = namedtuple('Bundle', 'results reusable')
Avatar = namedtuple('Avatar', 'accountDBID')
Personal = namedtuple('Personal', 'avatar isObserver')


class Reusable(object):
    def __init__(self, raw, outcome, observer):
        self.arenaUniqueID = raw['arenaUniqueID']
        self.bonusType = raw['common']['bonusType']
        self.personal = Personal(Avatar(raw['personal']['avatar']['accountDBID']), observer)
        self.outcome = outcome

    def getPersonalTeamResult(self):
        return self.outcome


class Controller(object):
    def __init__(self, bundle):
        self.bundle = bundle

    def getResults(self):
        return self.bundle


class Event(list):
    def __iadd__(self, callback):
        if callback not in self:
            self.append(callback)
        return self

    def __isub__(self, callback):
        if callback in self:
            self.remove(callback)
        return self

    def __call__(self, *args):
        for callback in self[:]:
            callback(*args)


class Scheduler(object):
    def __init__(self):
        self.pending = []

    def schedule(self, callback, delay=0):
        self.pending.append(callback)
        return callback

    def cancel(self, callback):
        self.pending.remove(callback)

    def run(self):
        # Each commit unit schedules the next one (one record per unit), so run until no unit remains.
        for _ in range(10000):
            if not self.pending:
                return
            for action in self.pending[:]:
                self.pending.remove(action)
                action()


def result(arena=1, outcome='win', observer=False, account=7, mode=1):
    vehicle = {'typeCompDescr': 65, 'accountDBID': account, 'damageDealt': 2000,
               'damageReceived': 805, 'damageBlockedByArmor': 1200, 'directHitsReceived': 8,
               'damageAssistedRadio': 150, 'damageAssistedTrack': 50, 'damageAssistedStun': 300,
               'kills': 1, 'spotted': 2, 'droppedCapturePoints': 5, 'capturePoints': 0,
               'shots': 10, 'directHits': 7, 'piercings': 5, 'originalXP': 900, 'xp': 1000,
               'autoRepairCost': 0, 'autoLoadCost': (100, 2), 'autoEquipCost': (200, 3, 4),
               'lifeTime': 220, 'deathCount': 1, 'deathReason': 0}
    return {'arenaUniqueID': arena, 'common': {'bonusType': mode, 'arenaTypeID': 4,
            'arenaCreateTime': NOW-300, 'duration': 240}, 'personal': {
            'avatar': {'accountDBID': account, 'xp': 1200, 'freeXP': 60}, 65: vehicle},
            'vehicles': {'forbidden': {'damageReceived': 9999}}}


def event_args(raw, outcome='win', observer=False):
    reusable = Reusable(raw, outcome, observer)
    return reusable, Controller(Bundle(raw, reusable)), None


def adapter():
    return BattleAdapter(1, -1, {'win':'victory', 'lose':'defeat', 'tie':'draw'},
                         lambda unused: u'Westfield')


class AdapterTests(unittest.TestCase):
    def test_personal_fields_and_outcomes(self):
        raw = result(18446744073709551615)
        for native, expected in [('win','victory'), ('lose','defeat'), ('tie','draw')]:
            reusable, controller, _ = event_args(raw, native)
            row = adapter().normalize(reusable, controller, ('NA','7'), NOW)
            self.assertEqual(row['result'], expected)
            self.assertEqual(row['arena_id'], '18446744073709551615')
            self.assertEqual(row['vehicle_id'], '65')
            self.assertEqual(row['map_id'], '4')
            self.assertEqual(row['map_name'], 'Westfield')
            self.assertEqual(row['battle_started_at'], NOW-300)
            self.assertEqual(row['battle_duration'], 240)
            self.assertIsNone(row['battle_ended_at'])
            self.assertEqual(row['lifetime'], 220)
            self.assertIs(row['survived'], False)
            self.assertEqual(row['deaths'], 1)
            self.assertEqual(row['damage_received'], 805)
            self.assertEqual(row['damage_dealt'], 2000)
            self.assertEqual(row['assistance_total'], 200)
            self.assertEqual(row['assistance_stun'], 300)
            self.assertIsNone(row['wnx_assistance'])
            self.assertEqual(row['base_xp'], 900)
            self.assertEqual(row['total_xp'], 1200)
            self.assertEqual(row['free_xp'], 60)
            self.assertEqual(row['repair_cost'], 0)
            self.assertEqual(row['ammunition_cost'], 100)
            self.assertEqual(row['consumables_cost'], 200)
            self.assertIsNone(row['net_credits'])
            self.assertEqual([row[k] for k in ('shots','hits','penetrations','kills',
                                               'spotted','defence_points','capture_points')],
                             [10,7,5,1,2,5,0])

    def test_absent_personal_fields_are_not_inferred(self):
        raw = result()
        data = raw['personal'][65]
        del data['damageReceived']
        del data['damageAssistedRadio']
        data['deathReason'] = -1
        reusable, controller, _ = event_args(raw)
        row = adapter().normalize(reusable, controller, ('NA','7'), NOW)
        self.assertIsNone(row['damage_received'])
        self.assertIsNone(row['assistance_total'])
        self.assertIs(row['survived'], True)

    def test_invalid_or_ineligible(self):
        for bad in (result(mode=2), result(account=8)):
            reusable, controller, _ = event_args(bad)
            with self.assertRaises(IgnoredResult):
                adapter().normalize(reusable, controller, ('NA','7'), NOW)
        reusable, controller, _ = event_args(result(), observer=True)
        with self.assertRaises(IgnoredResult):
            adapter().normalize(reusable, controller, ('NA','7'), NOW)
        raw = result()
        raw['common']['arenaCreateTime'] = 0
        reusable, controller, _ = event_args(raw)
        with self.assertRaises(ValueError):
            adapter().normalize(reusable, controller, ('NA','7'), NOW)


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-collector-')
        self.addCleanup(shutil.rmtree, self.root)
        self.scheduler = Scheduler()
        self.event = Event()
        self.now = NOW
        self.replaying = False
        self.history = storage.History(self.root, 'NA', 7)
        self.collector = BattleCollector(self.root, adapter(), self.scheduler.schedule,
                                         self.scheduler.cancel, lambda: self.replaying,
                                         lambda: self.now)
        self.addCleanup(self.collector.close)
        self.collector.login('NA', 7, self.event)
        self.collector.observe_arena(1, False)
        self.messages = []
        messages = self.messages

        class Capture(logging.Handler):
            def emit(self, record):
                messages.append(record.getMessage())

        handler = Capture()
        LOG.addHandler(handler)
        self.addCleanup(LOG.removeHandler, handler)

    def test_idempotent_rebind_after_native_clear_and_shutdown(self):
        self.collector.login('NA', 7, self.event)
        self.assertEqual(len(self.event), 1)
        del self.event[:]
        self.collector.bind(self.event)
        self.collector.bind(self.event)
        self.assertEqual(len(self.event), 1)
        self.collector.close()
        self.collector.close()
        self.assertEqual(len(self.event), 0)

    def test_late_result_after_next_battle_and_reset(self):
        logical = sessions.Sessions(NOW-400)
        logical.reset(NOW)
        self.now += 60
        self.collector.observe_arena(2, False)
        first = result()
        self.event(*event_args(first))
        self.assertEqual(self.history.load(), [])
        self.scheduler.run()
        rows = self.history.load()
        self.assertEqual(rows[0]['vehicle_id'], '65')
        self.assertEqual(rows[0]['result_received_at'], NOW+60)
        self.assertEqual(logical.select(rows, 'current', self.now)[1], [])
        self.assertEqual(logical.select(rows, '6h', self.now)[1], rows)
        self.assertEqual(first['personal'][65]['damageReceived'], 805)

    def test_repeat_enrichment_conflict_and_explicit_correction(self):
        missing = result()
        del missing['personal'][65]['damageReceived']
        for raw in (missing, missing, result()):
            self.event(*event_args(raw))
        self.assertEqual(len(self.scheduler.pending), 1)
        self.scheduler.run()
        self.assertEqual(self.history.load()[0]['damage_received'], 805)
        bad = result()
        bad['personal'][65]['damageReceived'] = 915
        self.collector.observe_arena(2, False)
        self.event(*event_args(bad))
        self.event(*event_args(result(2)))
        self.scheduler.run()
        self.assertEqual(len(self.history.load()), 2)
        self.assertTrue(any('Conflicting result' in msg for msg in self.messages))
        self.collector.logout()
        reusable, controller, _ = event_args(bad)
        row = adapter().normalize(reusable, controller, ('NA','7'), NOW)
        self.assertEqual(self.history.upsert(row, correction=True), 'corrected')

    def test_stale_listener_stale_timer_and_reconnect(self):
        old_listener = self.event[0]
        self.event(*event_args(result()))
        old_timer = self.scheduler.pending[0]
        self.collector.logout()
        old_listener(*event_args(result()))
        old_timer()
        self.assertEqual(self.history.load(), [])
        self.assertEqual(self.scheduler.pending, [])
        self.collector.login('NA', 7, self.event)
        self.assertEqual(len(self.scheduler.pending), 1)
        self.scheduler.run()
        self.assertEqual(len(self.history.load()), 1)

    def test_account_and_realm_switch(self):
        self.event(*event_args(result()))
        self.collector.login('NA', 8, self.event)
        self.collector.observe_arena(1, False)
        self.event(*event_args(result(account=7)))
        self.event(*event_args(result(account=8)))
        self.scheduler.run()
        self.assertEqual(self.history.load(), [])
        self.assertEqual(len(storage.History(self.root, 'NA', 8).load()), 1)
        self.collector.login('EU', 8, self.event)
        self.event(*event_args(result(account=8)))
        self.scheduler.run()
        self.assertEqual(storage.History(self.root, 'EU', 8).load(), [])
        self.collector.observe_arena(1, False)
        self.event(*event_args(result(account=8)))
        self.scheduler.run()
        self.assertEqual(len(storage.History(self.root, 'EU', 8).load()), 1)

    def test_replay_observer_special_and_invalid_result(self):
        self.replaying = True
        self.event(*event_args(result()))
        self.collector.observe_arena(1, True)
        self.replaying = False
        self.event(*event_args(result()))
        self.event(*event_args(result(2)))
        self.collector.observe_arena(2, False)
        for raw, observer in ((result(2, mode=2), False), (result(2), True)):
            self.event(*event_args(raw, observer=observer))
        bad = result(2)
        bad['personal'][65]['damageReceived'] = 'bad'
        self.event(*event_args(bad))
        self.scheduler.run()
        self.assertEqual(self.history.load(), [])
        self.assertTrue(any('validation' in msg for msg in self.messages))

    def test_persistence_retry_reuses_index(self):
        # Schema 2: the first chunk publication fails after the batch is journaled. The pending row is kept, the
        # retry replays the journal, and the battle is committed exactly once. Duplicates are acknowledged.
        real_publish = partitioned.publish
        failures = []

        def flaky_publish(path, raw):
            if os.sep + 'partitions' + os.sep in path and not failures:
                failures.append(path)
                raise IOError('synthetic error')
            return real_publish(path, raw)

        partitioned.publish = flaky_publish
        try:
            self.event(*event_args(result()))
            self.scheduler.run()
            self.assertEqual(len(failures), 1)
            self.assertEqual(len(self.history.load()), 1)
            self.assertEqual(self.history.pending_count(), 0)
            self.event(*event_args(result()))
            self.scheduler.run()
            self.assertEqual(len(self.history.load()), 1)
            self.assertEqual(self.history.pending_count(), 0)
        finally:
            partitioned.publish = real_publish
