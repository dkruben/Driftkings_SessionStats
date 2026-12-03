import json
import os
import shutil
import tempfile
import unittest

from driftkings_sessionstats.view import dgi_ui
from driftkings_sessionstats.data import partitioned, storage
from driftkings_sessionstats.core.collector import BattleCollector
from fixtures import NOW, record


def attach_owner(collector, root, realm, account):
    """Test helper: the owner context as login() establishes it, including the account store."""
    collector.owner = (realm, account)
    collector._store = storage.History(root, realm, account)


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-ui-')
        self.addCleanup(shutil.rmtree, self.root)
        self.now = [NOW]
        self.collector = BattleCollector(self.root, None, None, None, lambda: False,
                                         lambda: self.now[0])
        self.addCleanup(self.collector.close)
        attach_owner(self.collector, self.root, 'NA', '7')
        self.history = storage.History(self.root, 'NA', 7)
        self.history.upsert_many([record('18446744073709551615', wnx_assistance=None),
            record(2, vehicle_id=2, battle_started_at=NOW-7*3600, wnx_assistance=None),
            record(3, vehicle_id=3, battle_started_at=NOW-25*3600, wnx_assistance=None)])
        self.ui = dgi_ui.HangarUI(self.collector, lambda key: {
            'name': 'Vehicle ' + key, 'tier': 8, 'class': 'heavyTank', 'icon': u'\u2603'*256})
        self.addCleanup(self.ui.close)
        self.provider = self.ui.provider
        self.resets = {}

    def run_request(self, op, **args):
        return self.provider.request(op, args, self.resets)

    def cache_wn8(self, ids):
        fname = os.path.join(self.root, 'source.json')
        with open(fname, 'wb') as stream:
            stream.write(storage.encode({'data': [dict(IDNum=i, expDamage=1000,
                expFrag=1, expSpot=1, expDef=1, expWinRate=50) for i in ids]}))
        self.provider.cache.import_file('wn8', fname, source='fixture', table_date='2026-11-26',
                                       version='2026-11-26', imported_on='2026-11-30')

    def test_windows_cache_and_partial_ratings(self):
        for period, count in (('current', 0), ('6h', 1), ('24h', 2), ('7d', 3)):
            value = self.run_request('overview', period=period)
            self.assertEqual(value['summary']['battles'], count)
            self.assertIsNone(value['summary']['wn8']['value'])
        self.assertIs(self.provider._data.sessions, self.collector.sessions)
        self.cache_wn8([1, 2])
        rated = self.run_request('overview', period='7d')
        self.assertEqual(rated['ratings'], {'wn8': 'available', 'wnx': 'assistance_unavailable'})
        self.assertEqual(rated['summary']['wn8']['eligible_battles'], 2)
        self.assertIsNone(rated['summary']['wnx']['value'])
        self.assertEqual(self.run_request('card', period='24h')['summary']['wn8']['coverage'], 1)
        self.assertIsNone(self.run_request('card')['summary']['wn8']['coverage'])
        with open(self.provider.cache._path('wn8'), 'wb') as stream:
            stream.write(b'{')
        self.assertEqual(self.run_request('card')['ratings']['wn8'], 'invalid')

    def test_paginated_snapshot_bounds_and_filters(self):
        self.history.upsert_many(record(i, vehicle_id=i, map_name=u'\u2603'*128)
                                 for i in range(100, 180))
        page = self.run_request('history_page', period='7d', limit=50)
        self.assertLess(len(page['page']['items']), 50)
        self.assertEqual(page['page']['items'][0]['arena_id'], '18446744073709551615')
        snapshot = self.provider._data
        self.now[0] += 10
        second = self.run_request('history_page', period='7d', limit=50, revision=page['revision'],
                                  offset=page['page']['next_offset'])
        self.assertEqual(page['as_of'], second['as_of'])
        self.assertIs(snapshot, self.provider._data)
        self.assertRaises(ValueError, self.run_request, 'vehicles', offset=1)
        self.assertRaises(ValueError, self.run_request, 'vehicles', limit=51)
        self.assertRaises(ValueError, self.run_request, 'vehicles', sort='invalid')
        self.assertRaises(ValueError, self.run_request, 'vehicles', account_id='8')
        filtered = self.run_request('vehicles', period='7d', sort='name', descending=False,
                                    tier=8, vehicle_class='heavytank', search='Vehicle 17')
        self.assertEqual(filtered['page']['total'], 10)
        self.assertEqual(self.run_request('vehicle', period='7d', vehicle_id='1')['summary']['battles'], 1)
        self.run_request('refresh', period='7d')
        self.assertRaises(ValueError, self.run_request, 'history_page', offset=1, revision=page['revision'])

    def test_reset_and_account_change(self):
        before = self.run_request('card', period='24h')
        self.assertRaises(ValueError, self.run_request, 'reset', request_id='one',
                          revision=before['revision'], confirmed=1)
        self.now[0] += 1
        args = dict(request_id='one', revision=before['revision'], confirmed=True)
        first = self.run_request('reset', **args)
        self.now[0] += 20
        self.assertEqual(first, self.run_request('reset', **args))
        self.assertEqual(self.collector.sessions.started_at, NOW+1)
        self.assertEqual(self.run_request('card', period='24h')['summary']['battles'], 2)
        attach_owner(self.collector, self.root, 'NA', '8')
        self.assertEqual(self.run_request('overview', period='7d')['summary']['battles'], 0)

    def test_commit_after_write_excludes_duplicate_and_failure(self):
        notifications = []

        def notify(owner):
            notifications.append((owner, len(self.history.load())))
            self.ui.committed(owner)

        self.collector.on_commit = notify
        first = self.run_request('card', period='7d')
        row = record(50)
        self.collector._store.accept(row)
        self.collector._flush()
        self.assertEqual(notifications, [(('NA', '7'), 4)])
        self.assertNotEqual(first['revision'], self.run_request('card', period='7d')['revision'])
        self.collector._store.accept(row)
        self.collector._flush()
        self.assertEqual(len(notifications), 1)

        def fail(rows):
            raise IOError('fixture failure')

        real_publish = partitioned.publish

        def fail_publish(path, raw):
            if os.sep + 'partitions' + os.sep in path:
                raise IOError('fixture failure')
            return real_publish(path, raw)

        partitioned.publish = fail_publish
        try:
            self.collector._store.accept(record(51))
            self.collector._flush()
        finally:
            partitioned.publish = real_publish
        self.assertEqual(len(notifications), 1)
        self.assertEqual(self.history.pending_count(), 1)      # the failed result is retained for retry

    def test_optional_start_and_compiled_dgi_transport(self):
        try:
            from driftkings_gameface import bridge, build_info, compatibility, diagnostics
            from driftkings_gameface.adapters import hangar_requests, natives
        except ImportError:
            self.assertFalse(self.ui.start())
            self.assertIsNone(self.collector.on_commit)
            self.assertEqual(len(self.history.load()), 3)
            return
        old_version = build_info.BUILD_VERSION
        self.addCleanup(setattr, build_info, 'BUILD_VERSION', old_version)
        build_info.BUILD_VERSION = '0.1.0-poc.99-unknown'   # diagnostic only: an unknown label must not disable the UI
        registered = []
        tree = natives.Natives(mods=natives.Natives(driftkings_sessionstats=natives.Natives(hangar=lambda: 73192)))
        native = natives.Natives(ViewModel=type('ViewModel', (object,), {}), R=tree,
                                 ViewComponent=type('Presenter', (object,), {}),
                                 IUserMissionPlugin=type('Plugin', (object,), {}),
                                 registerUserMissionPlugins=registered.extend)
        client = compatibility.ClientInfo('NA', '2.4.2.0', (
            compatibility.API_USER_MISSION_PLUGINS, compatibility.API_WULF_VIEW,
            compatibility.API_RESOURCE_TREE))
        detect, load = natives.detect_client_info, natives.load_hangar
        try:
            natives.detect_client_info = lambda: client
            natives.load_hangar = lambda: native
            self.assertTrue(self.ui.start())
            self.assertEqual(len(registered), 1)
            self.assertEqual(self.collector.on_commit, self.ui.committed)
        finally:
            natives.detect_client_info, natives.load_hangar = detect, load
            self.ui.close()
        self.assertIsNone(self.collector.on_commit)
        self.assertFalse(registered[0].isPluginEnabled())

        class Sink(bridge.ViewSink):
            def is_available(self):
                return True

            def send(self, message):
                self.message = message

            def send_ack(self, message):
                self.ack = json.loads(message)

        sink = Sink()
        channel = bridge.BridgeChannel(dgi_ui.COMPONENT, require_js_ready=False)
        channel.instance_id = 'hangar#1'
        channel.attach(sink)
        adapt = hangar_requests.register(channel, dgi_ui.OWNER, channel.instance_id,
                                        lambda: channel.state != bridge.CLOSED,
                                        diagnostics.default_collector())
        dispose = self.ui.configure(channel, sink)
        self.assertTrue(channel.handle_command('onReady').ok)
        self.assertEqual(sink.ack['instance_id'], 'hangar#1')

        def request(op, args, ident='x'*64):
            raw = json.dumps(dict(request_id=ident, instance_id='hangar#1', operation=op, args=args))
            self.assertTrue(channel.handle_command('onRequest', adapt({'request': raw})).ok)
            self.assertLessEqual(len(sink.message.encode('utf-8')), 64*1024)
            payload = json.loads(sink.message)['data']
            self.assertEqual(payload['request_id'], ident)
            return payload['value']

        self.history.upsert_many(record(i, vehicle_id=i, map_name=u'\u2603'*128)
                                 for i in range(100, 152))
        page = request('history_page', {'period': '7d', 'limit': 50})
        self.assertLess(len(page['page']['items']), 50)
        request('reset', dict(confirmed=True, revision=page['revision'], request_id='reset-1'), 'reset-1')
        self.now[0] += 25
        self.assertEqual(request('reset', dict(confirmed=True, revision=page['revision'],
                                              request_id='reset-1'), 'reset-1')['as_of'], NOW)
        attach_owner(self.collector, self.root, 'NA', '8')
        self.ui.context_changed()
        self.assertEqual(json.loads(sink.message)['type'], 'sessionstats.invalidate')
        self.assertEqual(request('overview', {'period':'7d'})['summary']['battles'], 0)
        dispose()
        channel.close()
        self.assertEqual(self.ui._ready, {})
        self.assertEqual(channel.handle_command('onRequest', {}).reason, 'closed')


if __name__ == '__main__':
    unittest.main()
