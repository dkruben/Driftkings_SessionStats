"""Native entry point exercised using synthetic client modules."""
import os
import shutil
import sys
import tempfile
import types
import unittest

from driftkings_sessionstats.data import storage
from driftkings_sessionstats.core.collector import BattleCollector
from fixtures import NOW
from test_collector import Event, Scheduler, event_args, result


class NativeEntryTests(unittest.TestCase):
    def test_vehicle_metadata_keeps_the_native_descriptor_identity(self):
        filename = os.path.join(os.path.dirname(__file__), '..', 'src', 'python', 'gui', 'mods',
                                'mod_driftkings_sessionstats.py')
        entry = {'__name__': 'dss_metadata_fixture'}
        with open(filename, 'rb') as stream:
            eval(compile(stream.read(), filename, 'exec'), entry)
        old_items = sys.modules.get('items')
        items = types.ModuleType('items')
        descriptor = type('Descriptor', (), {'userString': u'Localized Tiger I', 'level': 11,
                                              'tags': {'heavyTank', 'premium'}})()
        descriptor.name = 'germany:G04_PzVI_Tiger_I_IGR'
        descriptors = {49: descriptor}
        items.vehicles = types.ModuleType('vehicles')
        items.vehicles.getVehicleType = descriptors.__getitem__
        sys.modules['items'] = items
        try:
            metadata = entry['_vehicle_metadata']
            self.assertEqual(metadata('49'), {'name': u'Localized Tiger I', 'tier': 11,
                                               'class': 'heavyTank', 'icon': descriptor.name})
            del descriptor.name
            self.assertIsNone(metadata('49')['icon'])
            self.assertIsNone(metadata('50'))
        finally:
            if old_items is None:
                del sys.modules['items']
            else:
                sys.modules['items'] = old_items

    def test_native_account_avatar_replay_and_shutdown(self):
        root = tempfile.mkdtemp(prefix='dss-native-double-')
        self.addCleanup(shutil.rmtree, root)
        base = os.path.join(os.path.dirname(__file__), '..', 'src', 'python')
        filename = os.path.join(base, 'gui', 'mods', 'mod_driftkings_sessionstats.py')
        entry = {'__name__': 'dss_native_fixture'}
        with open(filename, 'rb') as stream:
            eval(compile(stream.read(), filename, 'exec'), entry)
        self.addCleanup(entry['fini'])
        os.makedirs(os.path.join(root, 'mods', '2.4.2.0'))
        for name, content in (
                ('version.xml', '<version.xml><version>v.2.4.2.0 #1010</version>'
                 '<meta><realm>NA</realm></meta></version.xml>'),
                ('paths.xml', '<root><Paths><Path>./mods/2.4.2.0</Path></Paths></root>')):
            with open(os.path.join(root, name), 'w') as stream:
                stream.write(content)
        resolve = entry['_storage_root']
        with self.assertRaises(ValueError):
            resolve('EU', root)
        storage_root = os.path.join(os.path.realpath(root), 'mods', 'configs',
                                    'driftkings_sessionstats')
        self.assertEqual(resolve('NA', root), storage_root)
        self.assertFalse(os.path.exists(storage_root))
        entry['_storage_root'] = lambda realm: resolve(realm, root)
        scheduler, event = Scheduler(), Event()

        class Account(object):
            databaseID = 7

        class Avatar(object):
            arena = object()
            arenaUniqueID = 1

            def isObserver(self):
                return False

        modules = {}

        def module(module_name, **fields):
            item = types.ModuleType(module_name)
            item.__dict__.update(fields)
            modules[module_name] = item
            if '.' in module_name:
                parent_name, child = module_name.rsplit('.', 1)
                parent = modules.get(parent_name)
                if parent is None:
                    parent = module(parent_name)
                    parent.__path__ = []
                setattr(parent, child, item)
            return item

        current = [Account()]
        playing = [False]
        module('BigWorld', player=lambda: current[0], callback=lambda delay, fn: scheduler.schedule(fn),
               cancelCallback=scheduler.cancel)
        module('BattleReplay', isPlaying=lambda: playing[0])
        messages = []
        module('debug_utils', LOG_NOTE=messages.append, LOG_WARNING=messages.append)
        player_events = module('PlayerEvents', g_playerEvents=types.ModuleType('playerEvents'))
        for name in ('onAvatarReady','onServerReplayEntering','onServerReplayExiting'):
            setattr(player_events.g_playerEvents, name, Event())
        modes = module('arenaModes', REGULAR=1)
        module('constants', ARENA_BONUS_TYPE=modes, CURRENT_REALM='NA', DEATH_REASON_ALIVE=-1)
        outcomes = module('resultTypes', WIN='win', DRAW='tie', DEFEAT='lose')
        module('gui.battle_results.settings', PLAYER_TEAM_RESULT=outcomes)
        service = types.ModuleType('service')
        service.onResultPosted = event
        module('skeletons.gui.battle_results', IBattleResultsService=object())
        deps = module('dependency', instance=lambda kind: service)
        i18n = module('i18n', makeString=lambda name: u'Westfield')
        module('helpers', dependency=deps, i18n=i18n)
        map_type = module('arena_type', name='#arenas:Westfield')
        module('ArenaType', g_cache={4:map_type})

        def use_isolated_root(resolved, adapter, schedule, cancel, replay, **options):
            self.assertEqual(resolved, storage_root)
            # The economic diagnostic is wired and inert by default (no activation file in this isolated root).
            self.assertIsNotNone(options.get('economic_probe'))
            return BattleCollector(resolved, adapter, schedule, cancel, replay, lambda: NOW, **options)
        entry['BattleCollector'] = use_isolated_root
        original = dict((name, sys.modules.get(name)) for name in modules)
        sys.modules.update(modules)
        try:
            entry['init']()
            entry['init']()
            self.assertEqual(len(event), 1)
            self.assertFalse(os.path.exists(storage_root))
            current[0] = Avatar()
            del event[:]
            entry['onAvatarBecomePlayer']()
            self.assertEqual(len(event), 1)
            player_events.g_playerEvents.onAvatarReady()
            event(*event_args(result()))
            scheduler.run()
            history = storage.History(storage_root, 'NA', 7)
            self.assertEqual(history.load()[0]['map_name'], u'Westfield')
            current[0].arenaUniqueID = 2
            playing[0] = True
            player_events.g_playerEvents.onAvatarReady()
            event(*event_args(result(2)))
            playing[0] = False
            event(*event_args(result(2)))
            scheduler.run()
            self.assertEqual(len(history.load()), 1)
            current[0] = Account()
            entry['onAccountBecomePlayer']()
            entry['onAccountShowGUI'](None)
            self.assertEqual(len(event), 1)
            entry['onDisconnected']()
            self.assertEqual(len(event), 0)
            entry['fini']()
            self.assertEqual(len(player_events.g_playerEvents.onAvatarReady), 0)
            for marker in ('Collector initialized', 'Results listener subscribed', 'Arena observed',
                           'normalize_ms=', 'load_ms=', 'commit_ms=', 'status=inserted',
                           'Replay or observer', 'Logout', 'Collector disposed',
                           'callback=onAvatarReady', 'reason=onAvatarBecomePlayer outcome=added',
                           'outcome=already_present', 'reason=replay_active', 'reason=unknown_arena',
                           'Battle context exited', 'Account context restored',
                           'Persistence scheduled', 'Persistence started', 'Mod fini'):
                self.assertTrue(any(marker in line for line in messages), marker)
            for idx, line in enumerate(messages):
                if 'reason=replay_active' in line or 'reason=unknown_arena' in line:
                    self.assertIn('Result event received', messages[idx - 2])
                    self.assertIn('Result identity resolved', messages[idx - 1])
        finally:
            for name, original_module in original.items():
                if original_module is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = original_module
