import shutil
import tempfile
import unittest

from driftkings_sessionstats.view import contract
from driftkings_sessionstats.statistics import sessions
from driftkings_sessionstats.data import storage
from fixtures import NOW, TABLES, record


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='dss-contract-test-')
        self.addCleanup(shutil.rmtree, self.root)
        self.history = storage.History(self.root, 'NA', 7)
        self.clock = sessions.Sessions(NOW-1000)

    def test_view_coherence_and_reset(self):
        arena = '18446744073709551615'
        self.history.upsert_many([record(arena), record(2, vehicle_id=2, result='draw')])
        interface = contract.SessionData(self.history, self.clock, TABLES, {
            1:{'name':u'\u0160koda test', 'tier':8, 'class':'heavy'},
            2:{'name':'Leopard 1', 'tier':10, 'class':'medium'},
        })
        payloads = (interface.card('24h',NOW), interface.overview('24h',NOW),
                    interface.vehicles('24h',NOW,sort='name',limit=1),
                    interface.vehicle('24h','1',NOW),
                    interface.history_page('24h',NOW,vehicle_id='1'))
        card, overview, vehicles, vehicle, history = [
            storage.decode(contract.serialize(payload)) for payload in payloads]
        self.assertEqual(card['summary']['battles'], overview['summary']['battles'])
        self.assertEqual(card['summary']['wn8'], overview['summary']['wn8'])
        self.assertEqual(vehicles['page']['total'], 2)
        self.assertEqual(vehicles['page']['next_offset'], 1)
        self.assertEqual(vehicle['summary']['battles'], history['page']['total'])
        self.assertEqual(history['page']['items'][0]['arena_id'], arena)
        filters = {'search':u'\u0161KODA', 'tier':8, 'vehicle_class':'Heavy'}
        filtered = interface.vehicles('24h',NOW,**filters)['page']
        self.assertEqual(filtered['total'], 1)
        self.assertEqual(filtered['items'][0]['vehicle']['vehicle_id'], '1')
        with self.assertRaises(ValueError):
            interface.reset(now=NOW)
        interface.reset(confirmed=True,now=NOW)
        self.assertEqual(interface.card('current',NOW)['summary']['battles'], 0)
        self.assertEqual(interface.card('24h',NOW)['summary']['battles'], 2)

    def test_history_pages_of_eleven_are_complete_ordered_isolated_and_within_budget(self):
        # Phase 17.7: the History view asks for 11 rows. Fifteen battles, maximal labels, a second account that must not leak.
        self.history.upsert_many(record(i, vehicle_id=i, map_name=u'\u2603'*128, battle_started_at=NOW-100*i)
                                 for i in range(1, 16))
        other = storage.History(self.root, 'NA', 8)
        other.upsert_many(record(500+i, account_id='8', vehicle_id=900+i, battle_started_at=NOW-50*i) for i in range(1, 6))
        metadata = dict((i, {'name': u'\u2603'*128, 'icon': u'\u2603'*256}) for i in range(1, 16))
        interface = contract.SessionData(self.history, self.clock, vehicles=metadata)
        first = interface.history_page('7d', NOW, offset=0, limit=11)
        self.assertEqual(first['page']['total'], 15)
        self.assertEqual(len(first['page']['items']), 11)
        self.assertEqual(first['page']['next_offset'], 11)
        second = interface.history_page('7d', NOW, offset=11, limit=11)
        self.assertEqual(len(second['page']['items']), 4)
        self.assertIsNone(second['page']['next_offset'])
        for payload in (first, second):
            self.assertLessEqual(len(contract.serialize(payload)), contract.MAX_PAYLOAD)
        items = first['page']['items'] + second['page']['items']
        arenas = [item['arena_id'] for item in items]
        self.assertEqual(len(set(arenas)), 15, 'no duplicate and no missing record between the pages')
        self.assertEqual(arenas, [str(i) for i in range(1, 16)], 'newest first, stable across pages')
        times = [item['battle_started_at'] for item in items]
        self.assertEqual(times, sorted(times, reverse=True))
        self.assertTrue(all(int(arena) < 500 for arena in arenas), 'account isolation')
        self.assertEqual(interface.history_page('7d', NOW, offset=0, limit=11)['page']['items'], first['page']['items'])
        # Boundaries: exactly one full page.
        exact = contract.SessionData(self.history, self.clock, vehicles=metadata).history_page('7d', NOW, offset=4, limit=11)
        self.assertEqual(len(exact['page']['items']), 11)

    def test_payload_budget_and_continuation(self):
        self.history.upsert_many(record(i, vehicle_id=i, map_name=u'\u2603'*128)
                                 for i in range(1,81))
        metadata = dict((i, {'name':u'\u2603'*128, 'icon':u'\u2603'*256}) for i in range(1,81))
        interface = contract.SessionData(self.history,self.clock,vehicles=metadata)
        for operation in (interface.vehicles, interface.history_page):
            offset = 0
            ids = []
            while offset is not None:
                payload = operation('7d',NOW,offset=offset,limit=50)
                self.assertLessEqual(len(contract.serialize(payload)), contract.MAX_PAYLOAD)
                page = payload['page']
                self.assertEqual(page['total'], 80)
                ids.extend(item['vehicle']['vehicle_id'] for item in page['items'])
                offset = page['next_offset']
            self.assertEqual(len(set(ids)), 80)
            self.assertEqual(len(ids), 80)
        with self.assertRaises(ValueError):
            interface.history_page('7d', NOW, limit=51)
        with self.assertRaises(ValueError):
            contract.serialize({'metric': float('inf')})
