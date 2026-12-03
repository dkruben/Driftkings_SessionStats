# -*- coding: utf-8 -*-
"""Collector activation: realm policy, native capability probe, realm and account isolation.

The real native entry module is evaluated with synthetic client modules (no game client).
"""
import os
import shutil
import sys
import tempfile
import types
import unittest

from driftkings_sessionstats.core import activation
from driftkings_sessionstats.data import models, storage

class Namespace(object):
    def __init__(self, **fields):
        self.__dict__.update(fields)


MOD = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'python',
                   'gui', 'mods', 'mod_driftkings_sessionstats.py')


class PolicyTests(unittest.TestCase):
    def test_validation_realms_enabled(self):
        self.assertEqual(activation.decide('EU'), (True, 'validation_realm'))
        self.assertEqual(activation.decide('NA'), (True, 'validation_realm'))

    def test_deferred_realms_stay_disabled(self):
        for realm in ('ASIA', 'CN', 'CT'):
            self.assertEqual(activation.decide(realm), (False, 'realm_deferred'), realm)

    def test_unknown_realms_rejected_and_never_mapped(self):
        for realm in ('RU', 'KR', 'eu', 'Na', '', None, 42, 'EU ', u'ЕU'):
            self.assertEqual(activation.decide(realm), (False, 'realm_unknown'), repr(realm))

    def test_missing_capabilities_reported_by_name(self):
        present = dict((name, True) for name in activation.REQUIRED_CAPABILITIES)
        self.assertEqual(activation.missing_capabilities(present), [])
        present['PlayerEvents.onServerReplayEntering'] = False
        del present['BigWorld.callback']
        self.assertEqual(activation.missing_capabilities(present),
                         ['BigWorld.callback', 'PlayerEvents.onServerReplayEntering'])


class IsolationTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-activation-')
        self.addCleanup(shutil.rmtree, self.root)

    def test_realm_and_account_histories_are_separate(self):
        from fixtures import record
        eu = storage.History(self.root, 'EU', 7)
        na = storage.History(self.root, 'NA', 7)
        other_account = storage.History(self.root, 'EU', 8)
        self.assertEqual(eu.upsert(record(5, realm='EU')), 'inserted')
        self.assertEqual(na.upsert(record(5, realm='NA')), 'inserted')
        self.assertEqual(len(other_account.load()), 0)
        self.assertEqual(len(storage.History(self.root, 'EU', 7).load()), 1)

    def test_unknown_realm_cannot_create_history(self):
        with self.assertRaises(ValueError):
            storage.History(self.root, 'RU', 7)
        with self.assertRaises(ValueError):
            models.realm_id('CN')


class NativeActivationTests(unittest.TestCase):
    """Loads the real entry module with synthetic client modules, then calls init()."""

    def load(self, realm, drop_capability=None):
        root = tempfile.mkdtemp(prefix='dss-native-activation-')
        self.addCleanup(shutil.rmtree, root)
        messages = []
        import logging
        from driftkings_sessionstats.core.log import LOG

        class Capture(logging.Handler):
            def emit(self, record):
                messages.append(record.getMessage())

        handler = Capture()
        previous_level = LOG.level
        LOG.addHandler(handler)
        LOG.setLevel(logging.DEBUG)
        self.addCleanup(LOG.removeHandler, handler)
        self.addCleanup(LOG.setLevel, previous_level)

        class Event(list):
            def __iadd__(self, handler):
                self.append(handler)
                return self

            def __isub__(self, handler):
                if handler in self:
                    self.remove(handler)
                return self

        events = types.ModuleType('playerEvents')
        for name in ('onAvatarReady', 'onServerReplayEntering', 'onServerReplayExiting'):
            if name != drop_capability:
                setattr(events, name, Event())
        clock = types.ModuleType('BigWorld')
        clock.player = lambda: None
        clock.callback = lambda delay, fn: None
        clock.cancelCallback = lambda handle: None
        replay = types.ModuleType('BattleReplay')
        replay.isPlaying = lambda: False
        debug = types.ModuleType('debug_utils')
        debug.LOG_NOTE = debug.LOG_WARNING = lambda text: None
        constants = types.ModuleType('constants')
        constants.CURRENT_REALM = realm
        constants.ARENA_BONUS_TYPE = Namespace(REGULAR=1)
        constants.DEATH_REASON_ALIVE = -1
        settings = types.ModuleType('gui.battle_results.settings')
        settings.PLAYER_TEAM_RESULT = Namespace(WIN='win', DRAW='tie', DEFEAT='lose')
        player_events = types.ModuleType('PlayerEvents')
        player_events.g_playerEvents = events
        injected = {'BigWorld': clock, 'BattleReplay': replay, 'debug_utils': debug, 'constants': constants,
                    'PlayerEvents': player_events, 'gui': types.ModuleType('gui'),
                    'gui.battle_results': types.ModuleType('gui.battle_results'),
                    'gui.battle_results.settings': settings}
        original = dict((name, sys.modules.get(name)) for name in injected)
        sys.modules.update(injected)

        def restore():
            for name, value in original.items():
                if value is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = value
        self.addCleanup(restore)

        entry = {'__name__': 'dss_activation_fixture'}
        with open(MOD, 'rb') as stream:
            eval(compile(stream.read(), MOD, 'exec'), entry)
        self.addCleanup(entry['fini'])
        opened = []

        class FakeCollector(object):
            owner = None
            sessions = Namespace(started_at=1700000000)
            on_commit = None

            def __init__(self, *args, **kwargs):
                opened.append(args)

            def diagnostic(self, *args, **kwargs):
                return None

            def close(self):
                return None

        entry['_storage_root'] = lambda realm_: root
        entry['BattleCollector'] = FakeCollector
        entry['_messages'] = messages
        entry['_opened'] = opened
        return entry

    def test_eu_and_na_enable_collector_on_the_same_package(self):
        for realm in ('EU', 'NA'):
            entry = self.load(realm)
            entry['init']()
            self.assertIsNotNone(entry['_collector'], realm)
            self.assertEqual(len(entry['_opened']), 1)
            entry['fini']()

    def test_deferred_and_unknown_realms_do_not_activate(self):
        for realm, reason in (('ASIA', 'realm_deferred'), ('RU', 'realm_unknown'), ('CT', 'realm_deferred')):
            entry = self.load(realm)
            entry['init']()
            self.assertIsNone(entry['_collector'], realm)
            self.assertEqual(entry['_opened'], [])
            self.assertTrue(any(('reason=%s' % reason) in line for line in entry['_messages']), realm)

    def test_missing_native_capability_disables_collector_with_named_reason(self):
        entry = self.load('EU', drop_capability='onServerReplayEntering')
        entry['init']()
        self.assertIsNone(entry['_collector'])
        self.assertTrue(any('missing=PlayerEvents.onServerReplayEntering' in line
                            for line in entry['_messages']))


if __name__ == '__main__':
    unittest.main()
